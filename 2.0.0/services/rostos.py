"""Detecta rostos na camera secundaria usando MediaPipe FaceDetector."""
import cv2

from config import FACE_MODEL


class DetectorRostos:
    def __init__(self, confianca_minima=0.45):
        if not FACE_MODEL.is_file():
            raise FileNotFoundError(f"Modelo de deteccao facial ausente: {FACE_MODEL}")
        import mediapipe as mp
        self.mp = mp
        options = mp.tasks.vision.FaceDetectorOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=str(FACE_MODEL)),
            running_mode=mp.tasks.vision.RunningMode.IMAGE,
            min_detection_confidence=confianca_minima,
        )
        self.detector = mp.tasks.vision.FaceDetector.create_from_options(options)

    def detectar(self, frame, desenhar=True):
        """Retorna lista de (x1, y1, x2, y2, score) e opcionalmente desenha as caixas no frame."""
        h, w = frame.shape[:2]
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        imagem = self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=rgb)
        resultado = self.detector.detect(imagem)
        rostos = []
        for det in resultado.detections:
            bbox = det.bounding_box
            x1 = max(0, int(bbox.origin_x))
            y1 = max(0, int(bbox.origin_y))
            x2 = min(w, int(bbox.origin_x + bbox.width))
            y2 = min(h, int(bbox.origin_y + bbox.height))
            score = float(det.categories[0].score) if det.categories else 0.0
            if x2 <= x1 or y2 <= y1:
                continue
            rostos.append((x1, y1, x2, y2, score))
            if desenhar:
                cv2.rectangle(frame, (x1, y1), (x2, y2), (60, 220, 120), 2)
                cv2.putText(
                    frame, f"rosto {score:.0%}", (x1, max(18, y1 - 6)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (60, 220, 120), 2,
                )
        return rostos

    def fechar(self):
        self.detector.close()


def recortar_rosto(frame, caixa, margem=0.25):
    """Recorta a regiao do rosto com uma margem proporcional para melhor visualizacao."""
    h, w = frame.shape[:2]
    x1, y1, x2, y2 = caixa[:4]
    bw, bh = x2 - x1, y2 - y1
    mx, my = int(bw * margem), int(bh * margem)
    rx1, ry1 = max(0, x1 - mx), max(0, y1 - my)
    rx2, ry2 = min(w, x2 + mx), min(h, y2 + my)
    if rx2 <= rx1 or ry2 <= ry1:
        return None
    return frame[ry1:ry2, rx1:rx2].copy()
