"""Suivi IoU simple : transforme les détections en pistes (segments)."""
from dataclasses import dataclass, field

import numpy as np

from .config import IOU_THRESHOLD, MAX_TRACK_SECONDS, TRACK_MAX_MISS


def iou(a, b) -> float:
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    ix0, iy0 = max(ax0, bx0), max(ay0, by0)
    ix1, iy1 = min(ax1, bx1), min(ay1, by1)
    iw, ih = max(0.0, ix1 - ix0), max(0.0, iy1 - iy0)
    inter = iw * ih
    if inter <= 0:
        return 0.0
    ua = (ax1 - ax0) * (ay1 - ay0) + (bx1 - bx0) * (by1 - by0) - inter
    return float(inter / max(ua, 1e-6))


@dataclass
class Track:
    """Une piste = un segment : même objet suivi dans le temps."""

    id: int
    label: str
    box: tuple
    t_start: float
    t_end: float
    best_score: float = 0.0
    best_quality: float = 0.0
    best_t: float = 0.0
    best_box: tuple = ()
    best_crop: np.ndarray | None = None
    missed: int = 0
    hits: int = 0
    frames: list = field(default_factory=list)


class IoUTracker:
    """Association gloutonne des détections par IoU ; garde le meilleur crop."""

    def __init__(self, iou_thr: float = IOU_THRESHOLD, max_miss: int = TRACK_MAX_MISS,
                 max_seconds: float = MAX_TRACK_SECONDS):
        self.iou_thr = iou_thr
        self.max_miss = max_miss
        self.max_seconds = max_seconds
        self._tracks: list[Track] = []
        self._next_id = 1

    def update(self, dets: list[dict], frame_bgr: np.ndarray, t: float) -> list[Track]:
        finished: list[Track] = []
        used = set()
        for tr in list(self._tracks):
            best_j, best_iou = -1, self.iou_thr
            for j, d in enumerate(dets):
                if j in used or d["label"] != tr.label:
                    continue
                v = iou(tr.box, d["box"])
                if v > best_iou:
                    best_j, best_iou = j, v
            if best_j >= 0:
                d = dets[best_j]
                used.add(best_j)
                tr.box = d["box"]
                tr.t_end = t
                tr.missed = 0
                tr.hits += 1
                self._keep_best(tr, d, frame_bgr, t)
            else:
                tr.missed += 1
                if tr.missed > self.max_miss:
                    finished.append(tr)
                    self._tracks.remove(tr)
                    continue
            if t - tr.t_start > self.max_seconds:
                finished.append(tr)
                self._tracks.remove(tr)
        for j, d in enumerate(dets):
            if j in used:
                continue
            tr = Track(id=self._next_id, label=d["label"], box=d["box"],
                       t_start=t, t_end=t)
            self._next_id += 1
            self._keep_best(tr, d, frame_bgr, t)
            self._tracks.append(tr)
        return finished

    @staticmethod
    def _keep_best(tr: Track, det: dict, frame_bgr: np.ndarray, t: float) -> None:
        x0, y0, x1, y1 = det["box"]
        area = (x1 - x0) * (y1 - y0)
        quality = det["score"] * float(area)
        if quality > tr.best_quality or tr.best_crop is None:
            tr.best_quality = quality
            tr.best_score = det["score"]
            tr.best_t = t
            tr.best_box = det["box"]
            h, w = frame_bgr.shape[:2]
            pad_x, pad_y = 0.08 * (x1 - x0), 0.08 * (y1 - y0)
            cx0, cy0 = int(max(0, x0 - pad_x)), int(max(0, y0 - pad_y))
            cx1, cy1 = int(min(w, x1 + pad_x)), int(min(h, y1 + pad_y))
            tr.best_crop = frame_bgr[cy0:cy1, cx0:cx1].copy()

    def flush(self) -> list[Track]:
        done, self._tracks = self._tracks, []
        return done
