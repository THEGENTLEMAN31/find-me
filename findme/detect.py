"""Détection d'objets (torchvision Faster R-CNN MobileNetV3, licence BSD)."""
import numpy as np
import torch
from torchvision.models.detection import (
    FasterRCNN_MobileNet_V3_Large_320_FPN_Weights,
    fasterrcnn_mobilenet_v3_large_320_fpn,
)

from .config import CROP_MIN_SIDE, DETECT_MAX, DETECT_SCORE


class Detector:
    """Renvoie des détections {label, score, box=(x0,y0,x1,y1)}."""

    def __init__(self, device: str = "cuda", score: float = DETECT_SCORE):
        weights = FasterRCNN_MobileNet_V3_Large_320_FPN_Weights.DEFAULT
        self.categories = list(weights.meta["categories"])
        self.model = fasterrcnn_mobilenet_v3_large_320_fpn(weights=weights).eval()
        self.device = torch.device(device)
        self.model.to(self.device)
        self.score = float(score)

    @torch.no_grad()
    def detect(self, bgr: np.ndarray) -> list[dict]:
        h, w = bgr.shape[:2]
        x = torch.from_numpy(np.ascontiguousarray(bgr[:, :, ::-1])).permute(2, 0, 1)
        x = x.float().div(255.0).to(self.device)
        out = self.model([x])[0]
        dets = []
        for box, label, score in zip(out["boxes"], out["labels"], out["scores"]):
            s = float(score)
            if s < self.score:
                continue
            x0, y0, x1, y1 = (float(v) for v in box.tolist())
            x0, y0 = max(0.0, x0), max(0.0, y0)
            x1, y1 = min(float(w), x1), min(float(h), y1)
            if (x1 - x0) < CROP_MIN_SIDE or (y1 - y0) < CROP_MIN_SIDE:
                continue
            dets.append({"label": self.categories[int(label)], "score": s,
                         "box": (x0, y0, x1, y1)})
        dets.sort(key=lambda d: d["score"], reverse=True)
        return dets[:DETECT_MAX]
