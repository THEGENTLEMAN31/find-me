"""Index local : ingestion des médias, embeddings, recherche."""
import hashlib
import json
import sqlite3
import time
from pathlib import Path

import cv2
import numpy as np

from .config import (CROP_MAX_SIDE, INDEX_DIR, MAX_TRACK_SECONDS, SAMPLE_FPS)
from .detect import Detector
from .embed import Embedder
from .tracking import IoUTracker

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".avi"}


SCHEMA = """
CREATE TABLE IF NOT EXISTS media(
  id INTEGER PRIMARY KEY, path TEXT UNIQUE, kind TEXT, sha1 TEXT UNIQUE,
  width INTEGER, height INTEGER, duration REAL, fps REAL, added REAL);
CREATE TABLE IF NOT EXISTS segments(
  id INTEGER PRIMARY KEY, media_id INTEGER, kind TEXT, label TEXT,
  t_start REAL, t_end REAL, score REAL, crop TEXT, box TEXT);
CREATE TABLE IF NOT EXISTS vectors(seg_id INTEGER, space TEXT, data BLOB);
CREATE INDEX IF NOT EXISTS idx_vec_seg ON vectors(seg_id);
"""


def _sha1(path: Path) -> str:
    h = hashlib.sha1()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _resize_max(img: np.ndarray, max_side: int) -> np.ndarray:
    h, w = img.shape[:2]
    if max(h, w) <= max_side:
        return img
    s = max_side / max(h, w)
    return cv2.resize(img, (max(1, int(w * s)), max(1, int(h * s))), interpolation=cv2.INTER_AREA)


def _crop_with_pad(img: np.ndarray, box, pad: float = 0.08) -> np.ndarray:
    h, w = img.shape[:2]
    x0, y0, x1, y1 = box
    px, py = pad * (x1 - x0), pad * (y1 - y0)
    cx0, cy0 = int(max(0, x0 - px)), int(max(0, y0 - py))
    cx1, cy1 = int(min(w, x1 + px)), int(min(h, y1 + py))
    return img[cy0:cy1, cx0:cx1].copy()


class Index:
    """Base SQLite + vecteurs float32 (un blob par (segment, espace))."""

    def __init__(self, root: Path | str = INDEX_DIR):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.crops = self.root / "crops"
        self.crops.mkdir(exist_ok=True)
        self.db = sqlite3.connect(self.root / "findme.db", check_same_thread=False)
        self.db.executescript(SCHEMA)
        self.db.commit()

    def close(self) -> None:
        self.db.close()

    def reset(self) -> None:
        self.db.executescript("DELETE FROM media; DELETE FROM segments; DELETE FROM vectors;")
        self.db.commit()
        for f in self.crops.glob("*.jpg"):
            f.unlink()

    def has_media(self, sha1: str) -> bool:
        return self.db.execute("SELECT 1 FROM media WHERE sha1=?", (sha1,)).fetchone() is not None

    def count_media(self) -> dict:
        return {k: n for k, n in self.db.execute("SELECT kind, COUNT(*) FROM media GROUP BY kind")}

    def add_media(self, path: str, kind: str, sha1: str, width: int, height: int,
                  duration: float | None = None, fps: float | None = None) -> int:
        cur = self.db.execute(
            "INSERT INTO media(path, kind, sha1, width, height, duration, fps, added) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (path, kind, sha1, width, height, duration, fps, time.time()))
        self.db.commit()
        return int(cur.lastrowid)

    def add_segment(self, media_id: int, kind: str, label: str, t_start: float | None,
                    t_end: float | None, score: float, crop_bgr: np.ndarray, box) -> int:
        cur = self.db.execute(
            "INSERT INTO segments(media_id, kind, label, t_start, t_end, score, crop, box) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (media_id, kind, label, t_start, t_end, float(score), "", json.dumps(list(box))))
        seg_id = int(cur.lastrowid)
        crop = _resize_max(crop_bgr, CROP_MAX_SIDE)
        cv2.imwrite(str(self.crops / f"{seg_id}.jpg"), crop, [cv2.IMWRITE_JPEG_QUALITY, 86])
        self.db.execute("UPDATE segments SET crop=? WHERE id=?", (f"{seg_id}.jpg", seg_id))
        self.db.commit()
        return seg_id

    def add_vector(self, seg_id: int, space: str, vec: np.ndarray) -> None:
        self.db.execute("INSERT INTO vectors(seg_id, space, data) VALUES (?,?,?)",
                        (seg_id, space, np.asarray(vec, dtype=np.float32).tobytes()))

    def commit(self) -> None:
        self.db.commit()

    def stats(self) -> dict:
        nseg = self.db.execute("SELECT COUNT(*) FROM segments").fetchone()[0]
        nvec = self.db.execute("SELECT COUNT(*) FROM vectors").fetchone()[0]
        return {"media": self.db.execute("SELECT COUNT(*) FROM media").fetchone()[0],
                "segments": nseg, "vectors": nvec,
                "crops": len(list(self.crops.glob("*.jpg")))}

    def _all_vectors(self):
        rows = self.db.execute("SELECT seg_id, space, data FROM vectors").fetchall()
        by_space: dict[str, tuple[list[int], np.ndarray]] = {}
        buf: dict[str, list] = {}
        for seg_id, space, data in rows:
            buf.setdefault(space, []).append((seg_id, np.frombuffer(data, dtype=np.float32)))
        for space, items in buf.items():
            ids = [i for i, _ in items]
            mat = np.stack([v for _, v in items]).astype(np.float32)
            by_space[space] = (ids, mat)
        return by_space

    def search(self, qvec: np.ndarray, top_k: int = 20) -> list[dict]:
        """Recherche cosine sur tous les espaces, meilleur score par segment."""
        q = qvec.reshape(-1).astype(np.float32)
        q /= max(float(np.linalg.norm(q)), 1e-8)
        best: dict[int, tuple[float, str]] = {}
        for space, (ids, mat) in self._all_vectors().items():
            scores = mat @ q
            for seg_id, s in zip(ids, scores):
                s = float(s)
                if seg_id not in best or s > best[seg_id][0]:
                    best[seg_id] = (s, space)
        ranked = sorted(best.items(), key=lambda kv: kv[1][0], reverse=True)[:top_k]
        out = []
        for seg_id, (score, space) in ranked:
            row = self.db.execute(
                "SELECT s.kind, s.label, s.t_start, s.t_end, s.score, s.crop, s.box, "
                "m.id, m.path, m.kind, m.duration FROM segments s JOIN media m ON m.id=s.media_id "
                "WHERE s.id=?", (seg_id,)).fetchone()
            if row is None:
                continue
            out.append({
                "seg_id": seg_id, "space": space, "kind": row[0], "label": row[1],
                "t_start": row[2], "t_end": row[3], "det_score": row[4], "crop": row[5],
                "box": json.loads(row[6]), "media_id": row[7], "media_path": row[8],
                "media_kind": row[9], "duration": row[10], "score": score,
            })
        return out


class Indexer:
    """Parcourt un dossier mixte (images + vidéos) et remplit l'index."""

    def __init__(self, index: Index, embedder: Embedder, detector: Detector,
                 sample_fps: float = SAMPLE_FPS, max_frames: int | None = None):
        self.index = index
        self.embedder = embedder
        self.detector = detector
        self.sample_fps = float(sample_fps)
        self.max_frames = max_frames
        self._pending: list[tuple[int, np.ndarray]] = []

    def _flush(self) -> None:
        if not self._pending:
            return
        ids = [i for i, _ in self._pending]
        imgs = [im for _, im in self._pending]
        vecs = self.embedder.embed_images(imgs)
        for i, v in zip(ids, vecs):
            self.index.add_vector(i, "object", v)
        self._pending = []
        self.index.commit()

    def _add_object(self, media_id: int, label: str, score: float, box, t0, t1, crop) -> None:
        seg_id = self.index.add_segment(media_id, "object", label, t0, t1, score, crop, box)
        self._pending.append((seg_id, crop))

    def _add_frame(self, media_id: int, t: float, frame: np.ndarray) -> None:
        seg_id = self.index.add_segment(media_id, "frame", "scene", t, t, 1.0, frame, (0, 0, 0, 0))
        thumb = _resize_max(frame, 384)
        self._pending.append((seg_id, thumb))
        if len(self._pending) >= 16:
            self._flush()

    def _index_image(self, path: Path, rel: str, sha1: str) -> None:
        img = cv2.imread(str(path))
        if img is None:
            return
        h, w = img.shape[:2]
        media_id = self.index.add_media(rel, "image", sha1, w, h)
        dets = self.detector.detect(img)
        for d in dets:
            crop = _crop_with_pad(img, d["box"])
            self._add_object(media_id, d["label"], d["score"], d["box"], None, None, crop)
        self._add_frame(media_id, -1.0, img)
        self._flush()

    def _index_video(self, path: Path, rel: str, sha1: str) -> None:
        cap = cv2.VideoCapture(str(path))
        if not cap.isOpened():
            return
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        step = max(int(round(fps / self.sample_fps)), 1)
        media_id = self.index.add_media(rel, "video", sha1, w, h, n / fps if fps else None, fps)
        tracker = IoUTracker()
        idx = 0
        sampled = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if idx % step != 0:
                idx += 1
                continue
            t = idx / fps
            if self.max_frames and sampled >= self.max_frames:
                break
            sampled += 1
            dets = self.detector.detect(frame)
            done = tracker.update(dets, frame, t)
            for tr in done:
                if tr.best_crop is not None:
                    self._add_object(media_id, tr.label, tr.best_score, tr.best_box,
                                     tr.t_start, tr.t_end, tr.best_crop)
            self._add_frame(media_id, t, frame)
            idx += 1
        for tr in tracker.flush():
            if tr.best_crop is not None:
                self._add_object(media_id, tr.label, tr.best_score, tr.best_box,
                                 tr.t_start, tr.t_end, tr.best_crop)
        self._flush()
        cap.release()

    def index_folder(self, folder: Path, corpus_root: Path | None = None,
                     progress=None) -> dict:
        folder = Path(folder)
        corpus_root = Path(corpus_root) if corpus_root else folder
        stats = {"images": 0, "videos": 0, "skipped": 0, "errors": 0}
        files = sorted(p for p in folder.rglob("*") if p.is_file())
        for i, path in enumerate(files):
            if path == self.index.root or self.index.root in path.parents:
                continue
            ext = path.suffix.lower()
            if ext not in IMAGE_EXT and ext not in VIDEO_EXT:
                continue
            try:
                rel = str(path.relative_to(corpus_root))
            except ValueError:
                rel = str(path)
            sha1 = _sha1(path)
            if self.index.has_media(sha1):
                stats["skipped"] += 1
                continue
            try:
                if ext in IMAGE_EXT:
                    self._index_image(path, rel, sha1)
                    stats["images"] += 1
                else:
                    self._index_video(path, rel, sha1)
                    stats["videos"] += 1
            except Exception as exc:  # noqa: BLE001
                print(f"[WARN] {path.name}: {exc}")
                stats["errors"] += 1
            if progress:
                progress(i + 1, len(files), path.name)
        return stats
