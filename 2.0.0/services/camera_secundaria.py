"""Buffer circular e clipes de evidencia mesclados (camera USB + gondola) com deteccao facial."""
import bisect
import collections
import logging
import threading
import time
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

from config import (
    CAMERA_USB_BACKEND, CAMERA_USB_HEIGHT, CAMERA_USB_WIDTH, VIDEO_AFTER_SECONDS,
    VIDEO_BEFORE_SECONDS, VIDEO_BUFFER_SECONDS, VIDEO_DIR, camera_usb_backend, camera_usb_source,
)

log = logging.getLogger(__name__)


def _rotular_painel(frame, texto):
    cv2.rectangle(frame, (8, 8), (190, 32), (20, 28, 24), -1)
    cv2.putText(frame, texto, (14, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (235, 242, 238), 1, cv2.LINE_AA)


def _painel_indisponivel(largura, altura, texto="Camera gondola indisponivel"):
    painel = np.full((altura, largura, 3), (26, 34, 30), dtype=np.uint8)
    (tw, th), _ = cv2.getTextSize(texto, cv2.FONT_HERSHEY_SIMPLEX, 0.65, 1)
    cv2.putText(
        painel, texto, (max(12, (largura - tw) // 2), (altura + th) // 2),
        cv2.FONT_HERSHEY_SIMPLEX, 0.65, (165, 180, 172), 1, cv2.LINE_AA,
    )
    return painel


def _ajustar_altura(frame, altura_alvo):
    h, w = frame.shape[:2]
    if h == altura_alvo:
        return frame
    nova_largura = max(1, int(round(w * (altura_alvo / h))))
    return cv2.resize(frame, (nova_largura, altura_alvo), interpolation=cv2.INTER_AREA)


def _frame_mais_proximo(instante, tempos, dados_lista, tolerancia=1.5):
    if not tempos:
        return None
    pos = bisect.bisect_left(tempos, instante)
    melhor_idx = None
    melhor_dist = tolerancia + 1.0
    for idx in (pos - 1, pos):
        if 0 <= idx < len(tempos):
            dist = abs(tempos[idx] - instante)
            if dist <= tolerancia and dist < melhor_dist:
                melhor_dist = dist
                melhor_idx = idx
    return dados_lista[melhor_idx] if melhor_idx is not None else None


def _reduzir_cinza(dados_jpeg):
    img = cv2.imdecode(np.frombuffer(dados_jpeg, np.uint8), cv2.IMREAD_GRAYSCALE)
    if img is None:
        return None
    return cv2.GaussianBlur(cv2.resize(img, (160, 120)), (5, 5), 0).astype(np.float32)


def _escolher_snapshot_gondola(tempos, dados_lista, alvo_instante):
    """Encontra o frame exato da mao/produto em movimento na gondola antes da balanca estabilizar."""
    if not tempos:
        return None
    candidatos = [i for i, t in enumerate(tempos) if (alvo_instante - 8.5) <= t <= (alvo_instante + 1.0)]
    if len(candidatos) < 3:
        return (
            _frame_mais_proximo(alvo_instante - 4.0, tempos, dados_lista, tolerancia=4.0)
            or _frame_mais_proximo(alvo_instante, tempos, dados_lista, tolerancia=6.0)
        )
    dados_antes = _frame_mais_proximo(alvo_instante - 9.0, tempos, dados_lista, tolerancia=3.0) or dados_lista[candidatos[0]]
    dados_depois = _frame_mais_proximo(alvo_instante + 2.0, tempos, dados_lista, tolerancia=4.0) or dados_lista[candidatos[-1]]
    base_antes = _reduzir_cinza(dados_antes)
    base_depois = _reduzir_cinza(dados_depois)
    if base_antes is None or base_depois is None:
        return dados_lista[candidatos[len(candidatos) // 2]]
    melhor_idx = candidatos[len(candidatos) // 2]
    melhor_score = -1.0
    for idx in candidatos:
        atual = _reduzir_cinza(dados_lista[idx])
        if atual is None:
            continue
        score = float(np.minimum(np.abs(atual - base_antes), np.abs(atual - base_depois)).mean())
        if score > melhor_score:
            melhor_score = score
            melhor_idx = idx
    return dados_lista[melhor_idx]


class CameraSecundaria:
    def __init__(self, fonte=None, pasta_saida=None, segundos_antes=None,
                 segundos_depois=None, fps_buffer=10, qualidade_jpeg=78,
                 segundos_buffer=None, largura=None, altura=None):
        self.fonte = camera_usb_source() if fonte is None else fonte
        self.largura = CAMERA_USB_WIDTH if largura is None else largura
        self.altura = CAMERA_USB_HEIGHT if altura is None else altura
        self._resolucao = None
        self.backend_nome = CAMERA_USB_BACKEND
        self.backend = camera_usb_backend(cv2)
        self.pasta_saida = Path(pasta_saida or VIDEO_DIR)
        self.segundos_antes = VIDEO_BEFORE_SECONDS if segundos_antes is None else segundos_antes
        self.segundos_depois = VIDEO_AFTER_SECONDS if segundos_depois is None else segundos_depois
        self.segundos_buffer = VIDEO_BUFFER_SECONDS if segundos_buffer is None else segundos_buffer
        self.fps_buffer = fps_buffer
        self.qualidade_jpeg = qualidade_jpeg
        self._duracao_armazenada = self.segundos_buffer + self.segundos_antes + self.segundos_depois + 1
        self._pasta_buffer = self.pasta_saida / ".buffer"
        self._pasta_buffer_gondola = self.pasta_saida / ".buffer_gondola"
        self._frames = collections.deque()
        self._frames_gondola = collections.deque()
        self._proximo_frame_gondola = 0.0
        self._bytes_buffer = 0
        self._lock = threading.RLock()
        self._parar = threading.Event()
        self._thread = None
        self._estado = "parado"
        self._erro = None
        self._gravacoes = {}

    def iniciar(self):
        with self._lock:
            if self._thread and self._thread.is_alive():
                return False
            self.pasta_saida.mkdir(parents=True, exist_ok=True)
            self._pasta_buffer.mkdir(parents=True, exist_ok=True)
            self._pasta_buffer_gondola.mkdir(parents=True, exist_ok=True)
            self._frames.clear()
            self._frames_gondola.clear()
            self._bytes_buffer = 0
            self._parar.clear()
            self._estado, self._erro = "conectando", None
            self._thread = threading.Thread(target=self._capturar, daemon=True, name="camera-usb")
            self._thread.start()
            return True

    def parar(self):
        self._parar.set()
        if self._thread:
            self._thread.join(timeout=5)
        with self._lock:
            self._estado = "parado"

    def registrar_frame_gondola(self, dados_jpeg, instante=None):
        """Guarda um quadro JPEG da camera principal (gondola) no buffer circular."""
        if not dados_jpeg:
            return
        agora = time.time() if instante is None else float(instante)
        with self._lock:
            if agora < self._proximo_frame_gondola:
                return
            self._proximo_frame_gondola = agora + (1 / self.fps_buffer)
            self._pasta_buffer_gondola.mkdir(parents=True, exist_ok=True)
            caminho = self._pasta_buffer_gondola / f"{int(agora * 1_000_000)}.jpg"
            try:
                caminho.write_bytes(dados_jpeg)
            except OSError:
                return
            self._frames_gondola.append((agora, caminho, len(dados_jpeg)))
            limite = agora - self._duracao_armazenada
            while self._frames_gondola and self._frames_gondola[0][0] < limite:
                _, antigo, _ = self._frames_gondola.popleft()
                antigo.unlink(missing_ok=True)

    def _abrir_camera(self):
        if self.backend is None:
            camera = cv2.VideoCapture(self.fonte)
        else:
            camera = cv2.VideoCapture(self.fonte, self.backend)
        if camera.isOpened() and self.largura and self.altura:
            camera.set(cv2.CAP_PROP_FRAME_WIDTH, self.largura)
            camera.set(cv2.CAP_PROP_FRAME_HEIGHT, self.altura)
            self._resolucao = "{}x{}".format(int(camera.get(cv2.CAP_PROP_FRAME_WIDTH)),
                                             int(camera.get(cv2.CAP_PROP_FRAME_HEIGHT)))
        return camera

    def _capturar(self):
        self._carregar_buffer()
        intervalo = 1 / self.fps_buffer
        proximo_frame = 0.0
        camera = None
        while not self._parar.is_set():
            try:
                camera = self._abrir_camera()
                if not camera.isOpened():
                    with self._lock:
                        self._estado, self._erro = "erro", f"Nao foi possivel abrir a camera USB {self.fonte}"
                    camera.release()
                    camera = None
                    self._parar.wait(3)
                    continue
                with self._lock:
                    self._estado, self._erro = "rodando", None
                while not self._parar.is_set():
                    if not camera.grab():
                        raise RuntimeError("Falha lendo a camera USB")
                    agora = time.time()
                    if agora < proximo_frame:
                        continue
                    proximo_frame = agora + intervalo
                    sucesso, imagem = camera.retrieve()
                    if not sucesso:
                        raise RuntimeError("Falha decodificando quadro da camera USB")
                    ok, jpeg = cv2.imencode(
                        ".jpg", imagem,
                        [cv2.IMWRITE_JPEG_QUALITY, self.qualidade_jpeg],
                    )
                    if ok:
                        with self._lock:
                            self._guardar_frame(agora, jpeg.tobytes())
            except Exception as erro:
                with self._lock:
                    self._estado, self._erro = "reconectando", str(erro)
                log.warning("Camera USB: %s; reconectando", erro)
                self._parar.wait(1)
            finally:
                if camera is not None:
                    camera.release()
                    camera = None
        with self._lock:
            self._estado = "parado"

    def _carregar_pasta(self, pasta):
        limite = time.time() - self._duracao_armazenada
        arquivos = []
        if not pasta.is_dir():
            return arquivos
        for caminho in pasta.glob("*.jpg"):
            try:
                instante = int(caminho.stem) / 1_000_000
            except ValueError:
                caminho.unlink(missing_ok=True)
                continue
            if instante < limite:
                caminho.unlink(missing_ok=True)
            else:
                arquivos.append((instante, caminho, caminho.stat().st_size))
        return sorted(arquivos, key=lambda item: item[0])

    def _carregar_buffer(self):
        arquivos_usb = self._carregar_pasta(self._pasta_buffer)
        arquivos_gondola = self._carregar_pasta(self._pasta_buffer_gondola)
        with self._lock:
            self._frames.extend(arquivos_usb)
            self._frames_gondola.extend(arquivos_gondola)
            self._bytes_buffer = sum(tamanho for _, _, tamanho in arquivos_usb)

    def _guardar_frame(self, instante, dados):
        caminho = self._pasta_buffer / f"{int(instante * 1_000_000)}.jpg"
        caminho.write_bytes(dados)
        self._frames.append((instante, caminho, len(dados)))
        self._bytes_buffer += len(dados)
        limite = instante - self._duracao_armazenada
        while self._frames and self._frames[0][0] < limite:
            _, antigo, tamanho = self._frames.popleft()
            self._bytes_buffer -= tamanho
            antigo.unlink(missing_ok=True)

    def _agendar(self, chave, prefixo, timestamp, ao_finalizar, campos_job):
        instante = timestamp.timestamp() if isinstance(timestamp, datetime) else float(timestamp)
        agora = time.time()
        if instante > agora + 1:
            raise ValueError("O timestamp da movimentacao nao pode estar no futuro")
        if agora - instante > self.segundos_buffer:
            raise ValueError("O timestamp esta fora do periodo de retencao do buffer")
        caminho = self.pasta_saida / f"{prefixo}.mp4"
        with self._lock:
            if self._estado != "rodando":
                raise RuntimeError("A camera USB nao esta pronta")
            if caminho.exists() or chave in self._gravacoes:
                raise ValueError("Ja existe uma gravacao para esse registro")
            if not self._frames or self._frames[0][0] > instante - self.segundos_antes:
                raise RuntimeError("O buffer ainda nao tem todos os segundos anteriores ao evento")
            if instante + self.segundos_depois <= agora and self._frames[-1][0] < instante + self.segundos_depois:
                raise RuntimeError("O buffer ainda nao contem o periodo posterior ao evento")
            job = {**campos_job, "status": "agendada", "caminho": None, "rosto": None, "erro": None}
            self._gravacoes[chave] = job
        tarefa = threading.Thread(
            target=self._gravar, args=(chave, prefixo, instante, ao_finalizar),
            daemon=True, name=f"video-{prefixo}",
        )
        tarefa.start()
        return dict(job)

    def agendar_gravacao(self, id_evento, timestamp):
        def _salvar(caminho, status, rosto, _gondola, _ambiente):
            from services.database import atualizar_video_evento
            atualizar_video_evento(id_evento, caminho, status, rosto)

        return self._agendar(
            id_evento, f"evento_{id_evento}", timestamp, _salvar, {"id_evento": id_evento}
        )

    def agendar_gravacao_variacao(self, id_variacao, timestamp):
        def _salvar(caminho, status, rosto, gondola, ambiente):
            from services.database import atualizar_video_variacao
            atualizar_video_variacao(id_variacao, caminho, status, rosto, gondola, ambiente)

        return self._agendar(
            ("variacao", id_variacao), f"variacao_{id_variacao}", timestamp, _salvar,
            {"id_variacao": id_variacao},
        )

    def _gravar(self, chave, prefixo, instante, ao_finalizar):
        caminho = None
        caminho_rosto = None
        caminho_gondola = None
        caminho_ambiente = None
        erro = None
        try:
            fim = instante + self.segundos_depois
            espera = fim - time.time()
            if espera > 0 and self._parar.wait(espera):
                raise RuntimeError("A API encerrou antes do fim do clipe")
            inicio = instante - self.segundos_antes
            with self._lock:
                janela_usb = [(t, p.read_bytes()) for t, p, _ in self._frames if inicio <= t <= fim and p.is_file()]
                janela_gondola = [
                    (t, p.read_bytes()) for t, p, _ in self._frames_gondola
                    if (inicio - 2.0) <= t <= (fim + 2.0) and p.is_file()
                ]
            self._validar_janela(janela_usb, inicio, fim)
            caminho, caminho_rosto, caminho_gondola, caminho_ambiente = self._escrever_video(
                prefixo, janela_usb, janela_gondola, instante=instante
            )
        except Exception as falha:
            erro = str(falha)
            log.exception("Falha gravando clipe %s", prefixo)
        with self._lock:
            self._gravacoes[chave].update(
                status="concluida" if caminho else "erro",
                caminho=caminho,
                rosto=caminho_rosto,
                erro=erro,
            )
        try:
            ao_finalizar(caminho, "concluida" if caminho else "erro", caminho_rosto, caminho_gondola, caminho_ambiente)
        except Exception:
            log.exception("Nao foi possivel atualizar o registro do clipe %s", prefixo)

    def _validar_janela(self, janela, inicio, fim):
        tolerancia = max(0.25, 2 / self.fps_buffer)
        if len(janela) < 2 or janela[0][0] > inicio + tolerancia or janela[-1][0] < fim - tolerancia:
            raise RuntimeError("O buffer nao contem todo o intervalo do clipe")
        maior_intervalo = max(1.0, 5 / self.fps_buffer)
        for anterior, atual in zip(janela, janela[1:]):
            if atual[0] - anterior[0] > maior_intervalo:
                raise RuntimeError("Ha uma interrupcao no buffer durante o intervalo do clipe")

    def _escrever_video(self, prefixo, janela_usb, janela_gondola=(), instante=None):
        if len(janela_usb) < 2:
            raise RuntimeError("Nao ha frames suficientes para montar o clipe")
        primeiro_usb = cv2.imdecode(np.frombuffer(janela_usb[0][1], np.uint8), cv2.IMREAD_COLOR)
        if primeiro_usb is None:
            raise RuntimeError("O primeiro frame do clipe esta corrompido")
        altura, largura_usb = primeiro_usb.shape[:2]

        tempos_gondola = [t for t, _ in janela_gondola]
        dados_gondola = [d for _, d in janela_gondola]

        largura_gondola = largura_usb
        if dados_gondola:
            amostra = cv2.imdecode(np.frombuffer(dados_gondola[0], np.uint8), cv2.IMREAD_COLOR)
            if amostra is not None:
                largura_gondola = _ajustar_altura(amostra, altura).shape[1]
        largura_total = largura_usb + largura_gondola

        duracao = janela_usb[-1][0] - janela_usb[0][0]
        fps = (len(janela_usb) - 1) / duracao if duracao > 0 else self.fps_buffer
        caminho = self.pasta_saida / f"{prefixo}.mp4"
        escritor = cv2.VideoWriter(
            str(caminho), cv2.CAP_MSMF, cv2.VideoWriter_fourcc(*"avc1"), fps, (largura_total, altura)
        )
        if not escritor.isOpened():
            escritor = cv2.VideoWriter(
                str(caminho), cv2.VideoWriter_fourcc(*"mp4v"), fps, (largura_total, altura)
            )
        if not escritor.isOpened():
            raise RuntimeError(f"Nao foi possivel criar o video {caminho.name}")

        detector_rostos = None
        try:
            from services.rostos import DetectorRostos, recortar_rosto
            detector_rostos = DetectorRostos()
        except Exception as erro_rosto:
            log.warning("Deteccao facial indisponivel para o clipe %s: %s", prefixo, erro_rosto)
            recortar_rosto = None

        placeholder = _painel_indisponivel(largura_gondola, altura)
        melhor_rosto = None  # (pontuacao, frame_limpo, caixa, frame_anotado)
        alvo_instante = janela_usb[len(janela_usb) // 2][0] if instante is None else float(instante)
        alvo_gondola = alvo_instante - 1.5
        melhor_dist_usb = float("inf")
        snapshot_usb = None

        try:
            for t, dados in janela_usb:
                frame_usb = cv2.imdecode(np.frombuffer(dados, np.uint8), cv2.IMREAD_COLOR)
                if frame_usb is None:
                    continue
                if frame_usb.shape[0] != altura or frame_usb.shape[1] != largura_usb:
                    frame_usb = cv2.resize(frame_usb, (largura_usb, altura), interpolation=cv2.INTER_AREA)

                if detector_rostos is not None:
                    frame_limpo = frame_usb.copy()
                    rostos = detector_rostos.detectar(frame_usb, desenhar=True)
                    fator_tempo = 1.0 if instante is None else 1.0 / (1.0 + abs(t - instante) / 4.0)
                    for caixa in rostos:
                        x1, y1, x2, y2, score = caixa
                        area = (x2 - x1) * (y2 - y1)
                        centro_x = ((x1 + x2) / 2.0) / max(1, largura_usb)
                        fator_centro = 1.0 - 0.35 * min(1.0, abs(centro_x - 0.5) * 2.0)
                        pontuacao = score * area * fator_centro * fator_tempo
                        if melhor_rosto is None or pontuacao > melhor_rosto[0]:
                            melhor_rosto = (pontuacao, frame_limpo, caixa, frame_usb.copy())

                dist_usb = abs(t - alvo_instante)
                if dist_usb < melhor_dist_usb:
                    melhor_dist_usb = dist_usb
                    snapshot_usb = frame_usb.copy()

                dados_g = _frame_mais_proximo(t, tempos_gondola, dados_gondola)
                frame_g = None
                if dados_g is not None:
                    frame_g = cv2.imdecode(np.frombuffer(dados_g, np.uint8), cv2.IMREAD_COLOR)
                if frame_g is None:
                    frame_g = placeholder.copy()
                else:
                    frame_g = cv2.resize(frame_g, (largura_gondola, altura), interpolation=cv2.INTER_AREA)

                _rotular_painel(frame_usb, "Ambiente (USB)")
                _rotular_painel(frame_g, "Gondola (YOLO)")
                mesclado = cv2.hconcat([frame_usb, frame_g])
                escritor.write(mesclado)
        finally:
            escritor.release()
            if detector_rostos is not None:
                detector_rostos.fechar()

        caminho_rosto = None
        if melhor_rosto is not None and recortar_rosto is not None:
            recorte = recortar_rosto(melhor_rosto[1], melhor_rosto[2])
            if recorte is not None and recorte.size > 0:
                arquivo_rosto = self.pasta_saida / f"rosto_{prefixo}.jpg"
                if cv2.imwrite(str(arquivo_rosto), recorte):
                    caminho_rosto = str(arquivo_rosto)

        # Snapshot da camera ambiente: prefere o frame do melhor rosto (pessoa a frente), senao o instante da balanca
        caminho_ambiente = None
        img_ambiente = melhor_rosto[3] if melhor_rosto is not None else snapshot_usb
        if img_ambiente is not None:
            arq_amb = self.pasta_saida / f"ambiente_{prefixo}.jpg"
            if cv2.imwrite(str(arq_amb), img_ambiente):
                caminho_ambiente = str(arq_amb)

        # Snapshot da camera da gondola no pico de movimento da mao/produto antes da estabilizacao da balanca
        caminho_gondola = None
        dados_snap_g = _escolher_snapshot_gondola(tempos_gondola, dados_gondola, alvo_instante)
        if dados_snap_g is not None:
            arq_gond = self.pasta_saida / f"gondola_{prefixo}.jpg"
            try:
                arq_gond.write_bytes(dados_snap_g)
                caminho_gondola = str(arq_gond)
            except OSError:
                pass

        return str(caminho), caminho_rosto, caminho_gondola, caminho_ambiente

    def status(self):
        with self._lock:
            duracao_buffer = self._frames[-1][0] - self._frames[0][0] if len(self._frames) > 1 else 0
            return {
                "status": self._estado,
                "erro": self._erro,
                "fonte": str(self.fonte),
                "backend": self.backend_nome,
                "resolucao": self._resolucao,
                "frames_buffer": len(self._frames),
                "frames_buffer_gondola": len(self._frames_gondola),
                "segundos_buffer": round(duracao_buffer, 1),
                "segundos_retencao": self.segundos_buffer,
                "segundos_antes": self.segundos_antes,
                "segundos_depois": self.segundos_depois,
                "megabytes_buffer": round(self._bytes_buffer / (1024 * 1024), 1),
            }

    def status_gravacao(self, id_evento):
        with self._lock:
            job = self._gravacoes.get(id_evento)
            return None if job is None else dict(job)


camera_secundaria = CameraSecundaria()
