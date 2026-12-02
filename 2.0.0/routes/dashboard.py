"""Dados resumidos para o painel inicial."""
import psycopg
from fastapi import APIRouter, HTTPException

from config import modelo_ativo
from services.database import conectar

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("")
def consultar_painel():
    try:
        with conectar() as banco:
            resumo = banco.execute(
                """SELECT
                     (SELECT count(*) FROM evento WHERE tipo = 'interacao_mao' AND data_inc >= (CURRENT_TIMESTAMP AT TIME ZONE 'UTC') - INTERVAL '24 hours') AS interacoes_24h,
                     (SELECT count(*) FROM variacao_balanca WHERE momento >= (CURRENT_TIMESTAMP AT TIME ZONE 'UTC') - INTERVAL '24 hours') AS variacoes_24h,
                     (SELECT count(*) FROM correlacao_retirada WHERE criada_em >= CURRENT_TIMESTAMP - INTERVAL '24 hours') AS correlacoes_24h,
                     (SELECT count(*) FROM evento e WHERE e.video_status IN ('nao_solicitado', 'agendada', 'erro')
                       AND EXISTS (SELECT 1 FROM correlacao_retirada c WHERE c.id_event = e.id_event)) AS clipes_pendentes_ou_com_erro"""
            ).fetchone()
            eventos = banco.execute(
                """SELECT id_event AS id, produto, produto_id,
                          data_inc AT TIME ZONE 'UTC' AS timestamp
                   FROM evento WHERE tipo = 'interacao_mao'
                   ORDER BY data_inc DESC, id_event DESC LIMIT 8"""
            ).fetchall()
            balanca = banco.execute(
                """SELECT id_variacao AS id, variacao_peso,
                          momento AT TIME ZONE 'UTC' AS timestamp,
                          video_path, video_status, rosto_path
                   FROM variacao_balanca ORDER BY momento DESC, id_variacao DESC LIMIT 8"""
            ).fetchall()
            correlacoes = banco.execute(
                """SELECT c.id_retirada, c.id_event, c.id_variacao, c.id_produto, c.nome_produto,
                          c.peso_produto, c.quantidade, c.estado, v.variacao_peso,
                          c.timestamp_camera, c.timestamp_balanca,
                          COALESCE(c.video_path, v.video_path) AS video_path,
                          COALESCE(NULLIF(c.video_status, 'nao_solicitado'), v.video_status, 'nao_solicitado') AS video_status,
                          COALESCE(c.rosto_path, v.rosto_path) AS rosto_path,
                          (v.video_path IS NOT NULL) AS video_por_variacao,
                          (v.rosto_path IS NOT NULL) AS rosto_por_variacao
                   FROM correlacao_retirada c
                   LEFT JOIN evento e ON e.id_event = c.id_event
                   LEFT JOIN variacao_balanca v ON v.id_variacao = c.id_variacao
                   ORDER BY c.criada_em DESC, c.id_retirada DESC LIMIT 8"""
            ).fetchall()
            fato = banco.execute("SELECT * FROM vw_tabela_fato LIMIT 20").fetchall()
            eficiencia = banco.execute("SELECT * FROM vw_eficiencia_identificacao").fetchone()
        for item in balanca:
            item["video_url"] = (
                f"/api/camera-secundaria/variacoes/{item['id']}/arquivo"
                if item["video_status"] == "concluida" and item["video_path"] else None
            )
            item["rosto_url"] = (
                f"/api/camera-secundaria/variacoes/{item['id']}/rosto"
                if item["rosto_path"] else None
            )
        for item in correlacoes:
            if item["video_status"] == "concluida" and item["video_path"]:
                item["video_url"] = (
                    f"/api/camera-secundaria/variacoes/{item['id_variacao']}/arquivo"
                    if item["video_por_variacao"]
                    else f"/api/camera-secundaria/gravacoes/{item['id_event']}/arquivo"
                )
            else:
                item["video_url"] = None
            if item["rosto_path"]:
                item["rosto_url"] = (
                    f"/api/camera-secundaria/variacoes/{item['id_variacao']}/rosto"
                    if item["rosto_por_variacao"]
                    else f"/api/camera-secundaria/gravacoes/{item['id_event']}/rosto"
                )
            else:
                item["rosto_url"] = None
        for item in fato:
            vid = item["id_variacao"]
            item["data_mov"] = item["data_mov"].isoformat() if item.get("data_mov") else None
            item["hora_mov"] = item["hora_mov"].strftime("%H:%M:%S") if item.get("hora_mov") else None
            item["video_url"] = (
                f"/api/camera-secundaria/variacoes/{vid}/arquivo"
                if item["video_status"] == "concluida" and item["video_path"] else None
            )
            item["rosto_url"] = f"/api/camera-secundaria/variacoes/{vid}/rosto" if item["rosto_identificado"] else None
            item["gondola_url"] = (
                f"/api/camera-secundaria/variacoes/{vid}/gondola" if item["frame_gondola_path"] else None
            )
            item["ambiente_url"] = (
                f"/api/camera-secundaria/variacoes/{vid}/ambiente" if item["frame_ambiente_path"] else None
            )
        return {
            "resumo": resumo,
            "eventos": eventos,
            "balanca": balanca,
            "correlacoes": correlacoes,
            "fato": fato,
            "eficiencia": eficiencia,
            "modelo_ativo": modelo_ativo(),
        }
    except psycopg.Error as erro:
        raise HTTPException(status_code=503, detail="Banco indisponivel; painel nao pode ser atualizado") from erro
