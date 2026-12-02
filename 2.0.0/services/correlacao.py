"""Encontra pares entre interacoes da camera e movimentacoes (retirada ou entrada) da balanca."""
import logging
from datetime import datetime, timezone

from config import (
    CORRELATION_INTERVAL_SECONDS,
    CORRELATION_WEIGHT_TOLERANCE,
    CORRELATION_WINDOW_SECONDS,
    VIDEO_BUFFER_SECONDS,
)
from services.database import (
    atualizar_video_variacao,
    conectar,
    marcar_video_variacao_agendado,
)
from services.camera_secundaria import camera_secundaria

logger = logging.getLogger(__name__)


def _carregar_candidatos(banco):
    """Busca pares dentro da janela no PostgreSQL (1 ou mais unidades) e limita o lote por ciclo."""
    return banco.execute(
        """SELECT e.id_event, e.produto_id, p.nome AS nome_produto, COALESCE(p.codigo_ean, '') AS codigo_ean, p.peso,
                  e.data_inc, v.id_variacao, v.variacao_peso, v.momento,
                  v.video_path, v.video_status, v.rosto_path,
                  ((CASE WHEN v.variacao_peso < 0 THEN -1 ELSE 1 END)
                   * GREATEST(1, ROUND(abs(v.variacao_peso) / p.peso)))::integer AS quantidade,
                  GREATEST(1, ROUND(abs(v.variacao_peso) / p.peso))::integer AS qtd_abs,
                  abs(extract(epoch FROM (v.momento - e.data_inc))) AS diferenca_tempo,
                  abs(abs(v.variacao_peso) - GREATEST(1, ROUND(abs(v.variacao_peso) / p.peso)) * p.peso)
                    / (GREATEST(1, ROUND(abs(v.variacao_peso) / p.peso)) * p.peso) AS diferenca_peso
           FROM evento e
           JOIN produto p ON p.id_produto = e.produto_id
           JOIN variacao_balanca v
             ON v.variacao_peso <> 0
            AND v.momento BETWEEN e.data_inc - (LEAST(1.5, %s) * INTERVAL '1 second')
                              AND e.data_inc + (%s * INTERVAL '1 second')
            AND abs(abs(v.variacao_peso) - GREATEST(1, ROUND(abs(v.variacao_peso) / p.peso)) * p.peso)
                <= LEAST(GREATEST(1, ROUND(abs(v.variacao_peso) / p.peso)) * p.peso * %s, p.peso * 0.45)
           WHERE e.tipo = 'interacao_mao'
             AND NOT EXISTS (
                 SELECT 1 FROM correlacao_retirada c WHERE c.id_event = e.id_event
             )
             AND NOT EXISTS (
                 SELECT 1 FROM correlacao_retirada c WHERE c.id_variacao = v.id_variacao
             )
           ORDER BY (CASE WHEN v.momento >= e.data_inc THEN 0 ELSE 1 END),
                    diferenca_tempo, diferenca_peso, qtd_abs, e.id_event, v.id_variacao
           LIMIT 1000""",
        (CORRELATION_WINDOW_SECONDS, CORRELATION_WINDOW_SECONDS,
         CORRELATION_WEIGHT_TOLERANCE),
    ).fetchall()


def correlacionar_pendentes():
    """Processa os dados persistidos; cada evento e variacao so entram uma vez."""
    with conectar() as banco:
        bloqueado = banco.execute("SELECT pg_try_advisory_xact_lock(2048002000) AS bloqueado").fetchone()
        if not bloqueado["bloqueado"]:
            return 0

        candidatos = _carregar_candidatos(banco)
        usados_eventos = set()
        usadas_variacoes = set()
        inseridas = 0
        for candidato in candidatos:
            if candidato["id_event"] in usados_eventos or candidato["id_variacao"] in usadas_variacoes:
                continue
            timestamp_camera = candidato["data_inc"].replace(tzinfo=timezone.utc)
            timestamp_balanca = candidato["momento"].replace(tzinfo=timezone.utc)
            estado = "retirada" if candidato["variacao_peso"] < 0 else "entrada"
            registro = banco.execute(
                """INSERT INTO correlacao_retirada
                       (id_event, id_variacao, id_produto, nome_produto, codigo_ean, peso_produto,
                        quantidade, timestamp_camera, timestamp_balanca, momento_retirada,
                        estado, video_path, video_status, rosto_path)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                   ON CONFLICT (id_event, id_variacao) DO NOTHING
                   RETURNING id_retirada""",
                (candidato["id_event"], candidato["id_variacao"], candidato["produto_id"],
                 candidato["nome_produto"], candidato["codigo_ean"], candidato["peso"],
                 candidato["quantidade"], timestamp_camera, timestamp_balanca, timestamp_balanca,
                 estado, candidato["video_path"], candidato["video_status"] or "nao_solicitado",
                 candidato["rosto_path"]),
            ).fetchone()
            if registro:
                if candidato["video_path"] or candidato["rosto_path"]:
                    banco.execute(
                        """UPDATE evento
                           SET video_path=COALESCE(video_path, %s),
                               video_status=CASE WHEN video_status='nao_solicitado' THEN %s ELSE video_status END,
                               rosto_path=COALESCE(rosto_path, %s)
                           WHERE id_event=%s""",
                        (candidato["video_path"], candidato["video_status"] or "nao_solicitado",
                         candidato["rosto_path"], candidato["id_event"]),
                    )
                usados_eventos.add(candidato["id_event"])
                usadas_variacoes.add(candidato["id_variacao"])
                inseridas += 1
        return inseridas


def agendar_videos_pendentes():
    """Pede um clipe mesclado para cada variacao da balanca ainda sem gravacao agendada."""
    with conectar() as banco:
        pendentes = banco.execute(
            """SELECT v.id_variacao, v.momento
               FROM variacao_balanca v
               WHERE v.video_status = 'nao_solicitado'
               ORDER BY v.momento DESC, v.id_variacao DESC
               LIMIT 50"""
        ).fetchall()

    agendados = 0
    for item in pendentes:
        timestamp = item["momento"]
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        idade = (datetime.now(timezone.utc) - timestamp).total_seconds()
        if idade > VIDEO_BUFFER_SECONDS:
            atualizar_video_variacao(item["id_variacao"], None, "erro")
            logger.warning("Clipe da variacao %s expirou antes de ser agendado", item["id_variacao"])
            continue
        try:
            camera_secundaria.agendar_gravacao_variacao(item["id_variacao"], timestamp)
        except (RuntimeError, ValueError) as erro:
            logger.info("Clipe da variacao %s aguardando camera: %s", item["id_variacao"], erro)
            continue
        marcar_video_variacao_agendado(item["id_variacao"])
        agendados += 1
    return agendados


def executar_correlacao_periodica(parar):
    """Executa uma varredura imediata e repete no intervalo configurado."""
    while not parar.is_set():
        try:
            quantidade = correlacionar_pendentes()
            if quantidade:
                logger.info("Correlacoes de retirada criadas: %s", quantidade)
            agendados = agendar_videos_pendentes()
            if agendados:
                logger.info("Clipes de retirada agendados: %s", agendados)
        except Exception:
            logger.exception("Falha ao processar correlacoes de retirada")
        parar.wait(CORRELATION_INTERVAL_SECONDS)
