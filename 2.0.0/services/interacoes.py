"""Dispara um evento quando a mao (MediaPipe ou YOLO) toca um produto por tempo suficiente."""
from datetime import datetime, timezone

from config import (
    INTERACAO_COOLDOWN,
    INTERACAO_DURACAO,
    INTERACAO_MEMORIA_PRODUTO,
    INTERACAO_TOLERANCIA,
)


def _fracao_sobreposicao(caixa_a, caixa_b):
    ax1, ay1, ax2, ay2 = caixa_a
    bx1, by1, bx2, by2 = caixa_b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    if ix2 <= ix1 or iy2 <= iy1:
        return 0.0
    area_inter = (ix2 - ix1) * (iy2 - iy1)
    area_a = max(1, (ax2 - ax1) * (ay2 - ay1))
    area_b = max(1, (bx2 - bx1) * (by2 - by1))
    return area_inter / min(area_a, area_b)


class ConfirmadorInteracoes:
    def __init__(
        self,
        duracao=INTERACAO_DURACAO,
        tolerancia=INTERACAO_TOLERANCIA,
        cooldown=INTERACAO_COOLDOWN,
        margem_px=12,
        min_sobreposicao_yolo=0.15,
        memoria_produto=INTERACAO_MEMORIA_PRODUTO,
    ):
        self.duracao = duracao
        self.tolerancia = tolerancia
        self.cooldown = cooldown
        self.margem_px = margem_px
        self.min_sobreposicao_yolo = min_sobreposicao_yolo
        self.memoria_produto = memoria_produto
        self.contatos = {}
        self.ultimo_envio = {}
        self._produtos_recentes = {}  # (classe, cx//60, cy//60) -> (produto_dict, visto_em)

    def _produtos_ativos(self, produtos, agora):
        """Combina produtos do frame atual com posicoes recentes (anti-oclusao na pegada rapida)."""
        for produto in produtos:
            x1, y1, x2, y2 = produto["caixa"]
            chave = (produto["classe"], ((x1 + x2) // 2) // 60, ((y1 + y2) // 2) // 60)
            self._produtos_recentes[chave] = (produto, agora)
        self._produtos_recentes = {
            k: v for k, v in self._produtos_recentes.items()
            if (agora - v[1]) <= self.memoria_produto
        }
        return [item[0] for item in self._produtos_recentes.values()]

    def atualizar(self, maos, produtos, agora, maos_yolo=None):
        candidatos_produto = self._produtos_ativos(produtos, agora)
        tocados = {}
        # 1. Prioridade para landmarks do MediaPipe
        for indice_mao, mao in enumerate(maos):
            for produto in candidatos_produto:
                x1, y1, x2, y2 = produto["caixa"]
                m = self.margem_px
                indices_pontos = [
                    i for i, p in enumerate(mao)
                    if (x1 - m) <= p[0] <= (x2 + m) and (y1 - m) <= p[1] <= (y2 + m)
                ]
                if not indices_pontos:
                    continue
                classe = produto["classe"]
                atual = tocados.get(classe)
                if atual is None or len(indices_pontos) > len(atual["pontos_mao"]):
                    tocados[classe] = {
                        "mao_id": indice_mao,
                        "pontos_mao": indices_pontos,
                        "metodo": "mediapipe",
                    }

        # 2. Fallback para deteccoes da classe 'mao' do YOLO
        for indice_mao, caixa_mao in enumerate(maos_yolo or ()):
            for produto in candidatos_produto:
                classe = produto["classe"]
                if classe in tocados:
                    continue
                if _fracao_sobreposicao(caixa_mao, produto["caixa"]) >= self.min_sobreposicao_yolo:
                    tocados[classe] = {
                        "mao_id": indice_mao,
                        "pontos_mao": None,
                        "metodo": "yolo_mao",
                    }

        # Remove contatos expirados antes de atualizar para evitar reaproveitar contato antigo
        self.contatos = {
            classe: valor
            for classe, valor in self.contatos.items()
            if (agora - valor["ultimo_visto"]) <= self.tolerancia
        }

        eventos = []
        for classe, info in tocados.items():
            contato = self.contatos.get(classe)
            if contato is None:
                contato = {"inicio": agora, "ultimo_visto": agora, "enviado": False}
                self.contatos[classe] = contato
            else:
                contato["ultimo_visto"] = agora

            em_cooldown = (agora - self.ultimo_envio.get(classe, -1e9)) < self.cooldown
            if not contato["enviado"] and not em_cooldown and (agora - contato["inicio"]) >= self.duracao:
                contato["enviado"] = True
                self.ultimo_envio[classe] = agora
                evento = {
                    "tipo": "interacao_mao",
                    "produto": classe,
                    "quantidade": 1,
                    "mao_id": info["mao_id"],
                    "metodo": info["metodo"],
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
                if info["pontos_mao"] is not None:
                    evento["pontos_mao"] = info["pontos_mao"]
                eventos.append(evento)

        return eventos


