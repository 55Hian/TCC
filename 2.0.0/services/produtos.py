"""Executa YOLO nos produtos e desenha as caixas detectadas."""
import logging

import cv2
import numpy as np
import torch
from ultralytics import YOLO

from config import CLASSES, CLASSES_ATIVAS, YOLO_CONF, YOLO_DEVICE, YOLO_IMGSZ, caminho_pesos

log = logging.getLogger(__name__)


class DetectorProdutos:
    def __init__(self):
        pesos = caminho_pesos()
        if not pesos.is_file():
            raise FileNotFoundError(f"Treine o modelo antes do monitoramento: {pesos}")
        self.modelo = YOLO(str(pesos))
        if list(self.modelo.names.values()) != CLASSES:
            raise ValueError(f"As classes do modelo devem ser {CLASSES}")
        desconhecidas = [c for c in CLASSES_ATIVAS if c not in CLASSES]
        if desconhecidas:
            raise ValueError(f"TCC_CLASSES_ATIVAS contem classes invalidas: {desconhecidas} (disponiveis: {CLASSES})")
        indices_ativos = [i for i, nome in enumerate(CLASSES) if nome in CLASSES_ATIVAS]
        dispositivo_alvo = YOLO_DEVICE or ("cuda:0" if torch.cuda.is_available() else "cpu")
        self.opcoes = {
            "verbose": False,
            "imgsz": YOLO_IMGSZ,
            "conf": YOLO_CONF,
            "classes": indices_ativos,
            "device": dispositivo_alvo,
        }
        # A primeira inferencia carrega o modelo no dispositivo; feita aqui, fora do laco de video.
        self.modelo(np.zeros((480, 640, 3), dtype=np.uint8), **self.opcoes)
        self.dispositivo = str(self.modelo.predictor.device) if getattr(self.modelo, "predictor", None) else str(self.modelo.device)
        log.info("YOLO carregado em %s (imgsz=%s, conf=%s, classes_ativas=%s)",
                 self.dispositivo, YOLO_IMGSZ, YOLO_CONF, CLASSES_ATIVAS)
        if self.dispositivo == "cpu" and not YOLO_DEVICE:
            log.warning("YOLO rodando na CPU: instale o PyTorch com CUDA para usar a GPU")

    def detectar_com_maos(self, frame):
        produtos = []
        maos = []
        for caixa in self.modelo(frame, **self.opcoes)[0].boxes:
            classe = int(caixa.cls[0])
            if classe >= len(CLASSES):
                continue
            x1, y1, x2, y2 = map(int, caixa.xyxy[0].tolist())
            nome = CLASSES[classe]
            if nome == "mao":
                maos.append((x1, y1, x2, y2))
                cv2.rectangle(frame, (x1, y1), (x2, y2), (220, 60, 220), 2)
                cv2.putText(frame, "mao", (x1, max(20, y1 - 6)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (220, 60, 220), 2)
                continue
            produto = {"classe": nome, "caixa": (x1, y1, x2, y2)}
            produtos.append(produto)
            cv2.rectangle(frame, (x1, y1), (x2, y2), (255, 160, 0), 2)
            cv2.putText(frame, produto["classe"], (x1, max(20, y1 - 6)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 160, 0), 2)
        return produtos, maos

    def detectar(self, frame):
        return self.detectar_com_maos(frame)[0]
