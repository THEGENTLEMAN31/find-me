"""Suivi IoU simple : transforme les détections en pistes (segments)."""
from dataclasses import dataclass, field

import numpy as np

from .config import IOU_THRESHOLD, MAX_TRACK_SECONDS, TRACK_MAX_GAP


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
    best_frame_seg: int | None = None
    missed: int = 0
    hits: int = 0
    frames: list = field(default_factory=list)


class IoUTracker:
    """Association gloutonne par IoU décroissant ; garde le meilleur crop.

    Les légendes différentes ne sont jamais associées. Une piste est clôturée
    après un trou temporel de ``max_gap`` secondes (l'échantillonnage peut être
    irrégulier à cause des coupes de plan) ou au-delà de ``max_seconds``.
    """

    def __init__(self, iou_thr: float = IOU_THRESHOLD, max_miss: int = 2,
                 max_seconds: float = MAX_TRACK_SECONDS,
                 max_gap: float = TRACK_MAX_GAP):
        self.iou_thr = iou_thr
        self.max_miss = max_miss
        self.max_gap = max_gap
        self.max_seconds = max_seconds
        self._tracks: list[Track] = []
        self._next_id = 1

    def update(self, dets: list[dict], frame_bgr: np.ndarray, t: float,
               frame_seg_id: int | None = None) -> list[Track]:
        finished: list[Track] = []
        # 1) clôture des pistes trop anciennes (trou temporel) et des pistes
        #    arrivées à 30 s (la détection courante démarrera un nouveau segment)
        for tr in list(self._tracks):
            if self.max_gap is not None and (t - tr.t_end) > self.max_gap:
                finished.append(tr)
                self._tracks.remove(tr)
            elif self.max_gap is None and tr.missed > self.max_miss:
                finished.append(tr)
                self._tracks.remove(tr)
            elif (t - tr.t_start) >= self.max_seconds:
                finished.append(tr)
                self._tracks.remove(tr)

        # 2) association globale gloutonne par IoU décroissant, un à un
        pairs = []
        for ti, tr in enumerate(self._tracks):
            for dj, d in enumerate(dets):
                if d["label"] != tr.label:
                    continue
                v = iou(tr.box, d["box"])
                if v >= self.iou_thr:
                    pairs.append((v, ti, dj))
        pairs.sort(key=lambda p: p[0], reverse=True)
        used_tracks, used_dets = set(), set()
        for v, ti, dj in pairs:
            if ti in used_tracks or dj in used_dets:
                continue
            used_tracks.add(ti)
            used_dets.add(dj)
            tr = self._tracks[ti]
            d = dets[dj]
            tr.box = d["box"]
            tr.t_end = t
            tr.missed = 0
            tr.hits += 1
            self._keep_best(tr, d, frame_bgr, t, frame_seg_id)

        # 3) pistes non appariées : compteur de trous (compat)
        for ti, tr in enumerate(self._tracks):
            if ti not in used_tracks:
                tr.missed += 1

        # 4) nouvelles pistes pour les détections orphelines
        for j, d in enumerate(dets):
            if j in used_dets:
                continue
            tr = Track(id=self._next_id, label=d["label"], box=d["box"],
                       t_start=t, t_end=t, hits=1)
            self._next_id += 1
            self._keep_best(tr, d, frame_bgr, t, frame_seg_id)
            self._tracks.append(tr)
        return finished

    @staticmethod
    def _keep_best(tr: Track, det: dict, frame_bgr: np.ndarray, t: float,
                   frame_seg_id: int | None = None) -> None:
        x0, y0, x1, y1 = det["box"]
        area = max(0.0, x1 - x0) * max(0.0, y1 - y0)
        quality = float(det["score"]) * area
        if quality > tr.best_quality or tr.best_crop is None:
            tr.best_quality = quality
            tr.best_score = float(det["score"])
            tr.best_t = t
            tr.best_box = tuple(det["box"])
            tr.best_frame_seg = frame_seg_id
            h, w = frame_bgr.shape[:2]
            pad_x, pad_y = 0.08 * (x1 - x0), 0.08 * (y1 - y0)
            cx0, cy0 = int(max(0, x0 - pad_x)), int(max(0, y0 - pad_y))
            cx1, cy1 = int(min(w, x1 + pad_x)), int(min(h, y1 + pad_y))
            crop = frame_bgr[cy0:cy1, cx0:cx1]
            if crop.size:
                tr.best_crop = crop.copy()

    def cut(self, t: float | None = None) -> list[Track]:
        """Clôt toutes les pistes actives (changement de plan)."""
        done, self._tracks = self._tracks, []
        return done

    def flush(self) -> list[Track]:
        done, self._tracks = self._tracks, []
        return done
