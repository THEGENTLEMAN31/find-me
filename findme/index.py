"""Index local : ingération des médias, embeddings, recherche et fusion."""
import hashlib
import json
import os
import queue
import re
import shutil
import sqlite3
import subprocess
import threading
import time
from pathlib import Path

import cv2
import numpy as np

from .config import (
    CROP_MAX_SIDE, DEFAULT_MAX_PER_MEDIA, CROP_JPEG_QUALITY, CROP_MIN_SIDE, DEDUP_GAP,
    EMBED_DIM, FFMPEG_SCENE_THRESHOLD, FRAME_JPEG_QUALITY, FRAME_MAX_SIDE,
    INDEX_SCHEMA_VERSION, MAX_TRACK_SECONDS, MIN_SINGLE_SCORE, MIN_TRACK_HITS,
    SAMPLE_FPS, SCENE_CUT_MIN_GAP, SCENE_CUT_THRESHOLD, SCENE_CUTS, TEMPORAL_AGG,
    TEMPORAL_SIGMA, TEMPORAL_WINDOW, TRACK_MAX_GAP, VECTOR_SCALE,
)
from .detect import Detector
from .embed import Embedder
from .tracking import IoUTracker

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".avi"}
VALID_SPACES = ("object", "frame")
VECTOR_ENCODING = "int8"

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(
  key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS media(
  id INTEGER PRIMARY KEY, path TEXT UNIQUE, kind TEXT, sha1 TEXT UNIQUE,
  width INTEGER, height INTEGER, duration REAL, fps REAL, added REAL,
  status TEXT DEFAULT 'complete');
CREATE TABLE IF NOT EXISTS segments(
  id INTEGER PRIMARY KEY, media_id INTEGER, kind TEXT, label TEXT,
  t_start REAL, t_end REAL, score REAL, crop TEXT, box TEXT,
  t_best REAL, frame_seg_id INTEGER);
CREATE INDEX IF NOT EXISTS idx_seg_media ON segments(media_id);
CREATE TABLE IF NOT EXISTS vectors(
  seg_id INTEGER, space TEXT, data BLOB, PRIMARY KEY(seg_id, space));
CREATE INDEX IF NOT EXISTS idx_vec_seg ON vectors(seg_id);
CREATE INDEX IF NOT EXISTS idx_vec_space ON vectors(space);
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
    return cv2.resize(img, (max(1, int(w * s)), max(1, int(h * s))),
                      interpolation=cv2.INTER_AREA)


def _crop_with_pad(img: np.ndarray, box, pad: float = 0.08) -> np.ndarray:
    h, w = img.shape[:2]
    x0, y0, x1, y1 = box
    px, py = pad * (x1 - x0), pad * (y1 - y0)
    cx0, cy0 = int(max(0, x0 - px)), int(max(0, y0 - py))
    cx1, cy1 = int(min(w, x1 + px)), int(min(h, y1 + py))
    return img[cy0:cy1, cx0:cx1].copy()


def _segment_time(sg: dict) -> float | None:
    """Instant représentatif d'un segment pour l'agrégation temporelle."""
    for key in ("t_best", "t_start", "t_end"):
        val = sg.get(key)
        if val is not None:
            return float(val)
    return None


def _build_temporal_kernels(ids: np.ndarray, segs: dict[int, dict], *,
                            window: float, sigma: float
                            ) -> list[tuple[np.ndarray, np.ndarray]]:
    """Construit les noyaux de lissage gaussien par vidéo (cache d'index).

    Chaque noyau associe les positions des frames d'une vidéo dans le tableau
    de scores à une matrice de poids normalisée (ligne = frame cible, colonne =
    frame source dans ±``window`` secondes).
    """
    groups: dict[int, list[tuple[int, float]]] = {}
    for pos, seg_id in enumerate(ids):
        sg = segs.get(int(seg_id))
        if not sg or sg.get("media_kind") != "video":
            continue
        t = _segment_time(sg)
        if t is None:
            continue
        groups.setdefault(int(sg["media_id"]), []).append((pos, t))
    win = max(float(window), 0.0)
    sig = max(float(sigma), 1e-6)
    kernels: list[tuple[np.ndarray, np.ndarray]] = []
    for items in groups.values():
        if len(items) < 2:
            continue
        items.sort(key=lambda it: it[1])
        positions = np.fromiter((p for p, _ in items), dtype=np.int64,
                                count=len(items))
        times = np.fromiter((t for _, t in items), dtype=np.float64,
                            count=len(items))
        d = np.abs(times[:, None] - times[None, :])
        weights = np.exp(-0.5 * (d / sig) ** 2).astype(np.float32)
        weights[d > win] = 0.0
        weights /= weights.sum(axis=1, keepdims=True)
        kernels.append((positions, weights))
    return kernels

# --- décodage vidéo rapide (ffmpeg + CUDA si disponible) ---------------------
FFMPEG = shutil.which("ffmpeg")
_FFMPEG_CUDA_OK: bool | None = None
_PTS_RE = re.compile(r"pts_time:\s*([0-9]+(?:\.[0-9]+)?)")


class _FFmpegError(RuntimeError):
    pass


def _ffmpeg_enabled() -> bool:
    return bool(FFMPEG) and os.environ.get("FINDME_FFMPEG", "1") != "0"


def _use_ffmpeg_cuda(path: Path) -> bool:
    """Teste une fois si le décodage CUDA ffmpeg fonctionne pour cette machine."""
    global _FFMPEG_CUDA_OK
    if _FFMPEG_CUDA_OK is not None:
        return _FFMPEG_CUDA_OK
    try:
        res = subprocess.run(
            [FFMPEG, "-v", "error", "-hwaccel", "cuda", "-i", str(path),
             "-frames:v", "1", "-f", "null", "-"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
        _FFMPEG_CUDA_OK = (res.returncode == 0)
    except Exception:  # noqa: BLE001
        _FFMPEG_CUDA_OK = False
    return _FFMPEG_CUDA_OK


def _iter_ffmpeg_frames(path: Path, step: int, scene_cuts: bool, use_cuda: bool):
    """Itère ``(t, frame_bgr)`` sélectionnés par ffmpeg (1 img/s + cuts)."""
    if scene_cuts:
        expr = (f"eq(mod(n,{step}),0)+gt(scene,{FFMPEG_SCENE_THRESHOLD})"
                f"*gte(t-prev_selected_t,{SCENE_CUT_MIN_GAP})")
    else:
        expr = f"eq(mod(n,{step}),0)"
    cmd = [FFMPEG, "-hide_banner", "-nostats", "-loglevel", "info"]
    if use_cuda:
        cmd += ["-hwaccel", "cuda"]
    cmd += ["-i", str(path), "-an", "-vf", f"select='{expr}',showinfo",
            "-fps_mode", "vfr", "-f", "image2pipe", "-c:v", "mjpeg", "-q:v", "2", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            bufsize=0)
    stamps: queue.Queue = queue.Queue()

    def _read_stderr():
        try:
            for raw in proc.stderr:
                line = raw.decode("utf-8", "replace")
                if "pts_time:" in line:
                    m = _PTS_RE.search(line)
                    if m:
                        stamps.put(float(m.group(1)))
        finally:
            stamps.put(None)

    reader = threading.Thread(target=_read_stderr, daemon=True)
    reader.start()
    buf = bytearray()
    try:
        while True:
            chunk = proc.stdout.read(1 << 16)
            if not chunk:
                break
            buf.extend(chunk)
            while True:
                start = buf.find(b"\xff\xd8")
                if start < 0:
                    if len(buf) > 1:
                        del buf[:-1]
                    break
                if start > 0:
                    del buf[:start]
                end = buf.find(b"\xff\xd9", 2)
                if end < 0:
                    break
                jpg = bytes(buf[:end + 2])
                del buf[:end + 2]
                try:
                    t = stamps.get(timeout=60)
                except queue.Empty as exc:
                    raise _FFmpegError("timestamp ffmpeg manquant") from exc
                if t is None:
                    raise _FFmpegError("timestamps ffmpeg épuisés")
                frame = cv2.imdecode(np.frombuffer(jpg, dtype=np.uint8),
                                     cv2.IMREAD_COLOR)
                if frame is None:
                    raise _FFmpegError("frame JPEG illisible")
                yield t, frame
        rc = proc.wait(timeout=60)
        if rc != 0:
            raise _FFmpegError(f"ffmpeg code {rc}")
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        reader.join(timeout=2.0)
        if proc.stdout:
            proc.stdout.close()
        if proc.stderr:
            proc.stderr.close()


class Index:
    """Base SQLite + cache numpy des vecteurs (un blob par segment et espace)."""

    def __init__(self, root: Path | str):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.crops = self.root / "crops"
        self.crops.mkdir(exist_ok=True)
        self.db = sqlite3.connect(self.root / "findme.db", check_same_thread=False)
        self._lock = threading.RLock()
        self.db.executescript(SCHEMA)
        self._migrate()
        self._vectors_cache: dict[str, tuple[np.ndarray, np.ndarray]] | None = None
        self._segments_cache: dict[int, dict] | None = None
        self._temporal_cache: dict[tuple[float, float], list] | None = None
        self.db.commit()

    # --- schéma / méta -------------------------------------------------------
    def _migrate(self) -> None:
        def cols(table: str) -> set[str]:
            return {r[1] for r in self.db.execute(f"PRAGMA table_info({table})")}

        mc = cols("media")
        if "status" not in mc:
            self.db.execute("ALTER TABLE media ADD COLUMN status TEXT DEFAULT 'complete'")
        sc = cols("segments")
        if "t_best" not in sc:
            self.db.execute("ALTER TABLE segments ADD COLUMN t_best REAL")
        if "frame_seg_id" not in sc:
            self.db.execute("ALTER TABLE segments ADD COLUMN frame_seg_id INTEGER")
        has_meta = "schema_version" in {r[0] for r in self.db.execute(
            "SELECT key FROM meta")}
        if not has_meta:
            nmedia = self.db.execute("SELECT COUNT(*) FROM media").fetchone()[0]
            self.db.execute("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)",
                            ("schema_version", "1" if nmedia else str(INDEX_SCHEMA_VERSION)))
            if nmedia:
                self.db.execute("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)",
                                ("embedding_model", "legacy"))
        self.db.commit()

    def _meta(self, key: str, default: str | None = None) -> str | None:
        row = self.db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row[0] if row else default

    def set_meta(self, key: str, value: str) -> None:
        with self._lock:
            self.db.execute("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)",
                            (key, str(value)))
            self.db.commit()

    def compatible(self, model_name: str | None = None) -> bool:
        if self._meta("schema_version") != str(INDEX_SCHEMA_VERSION):
            return False
        stored = self._meta("embedding_model")
        if model_name and stored and stored != model_name:
            return False
        return True

    def require_compatible(self, model_name: str | None = None) -> None:
        if not self.compatible(model_name):
            raise ValueError(
                "Index incompatible ou obsolète (schéma/modèle) : relancez "
                "`findme index <corpus> --reset`.")

    def close(self) -> None:
        with self._lock:
            self.db.close()

    def reset(self) -> None:
        with self._lock:
            self.db.executescript(
                "DELETE FROM vectors; DELETE FROM segments; DELETE FROM media;")
            self.db.execute("DELETE FROM meta")
            self.db.execute("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)",
                            ("schema_version", str(INDEX_SCHEMA_VERSION)))
            self.db.commit()
            for f in self.crops.glob("*.jpg"):
                f.unlink()
            self._invalidate()

    def _invalidate(self) -> None:
        self._vectors_cache = None
        self._segments_cache = None
        self._temporal_cache = None

    def _temporal_kernels(self, ids: np.ndarray, segs: dict[int, dict],
                          window: float, sigma: float
                          ) -> list[tuple[np.ndarray, np.ndarray]]:
        key = (round(float(window), 6), round(float(sigma), 6))
        with self._lock:
            if self._temporal_cache is None:
                self._temporal_cache = {}
            cached = self._temporal_cache.get(key)
        if cached is not None:
            return cached
        kernels = _build_temporal_kernels(ids, segs, window=window, sigma=sigma)
        with self._lock:
            if self._temporal_cache is not None:
                self._temporal_cache[key] = kernels
        return kernels

    # --- écriture ------------------------------------------------------------
    def has_media(self, sha1: str) -> bool:
        row = self.db.execute(
            "SELECT 1 FROM media WHERE sha1=? AND status='complete'", (sha1,)).fetchone()
        return row is not None

    def media_by_sha1(self, sha1: str) -> dict | None:
        row = self.db.execute(
            "SELECT id, path, sha1, status FROM media WHERE sha1=?", (sha1,)).fetchone()
        return {"id": row[0], "path": row[1], "sha1": row[2], "status": row[3]} if row else None

    def media_by_path(self, path: str) -> dict | None:
        row = self.db.execute(
            "SELECT id, path, sha1, status FROM media WHERE path=?", (path,)).fetchone()
        return {"id": row[0], "path": row[1], "sha1": row[2], "status": row[3]} if row else None

    def count_media(self) -> dict:
        return {k: n for k, n in self.db.execute(
            "SELECT kind, COUNT(*) FROM media GROUP BY kind")}

    def add_media(self, path: str, kind: str, sha1: str, width: int, height: int,
                  duration: float | None = None, fps: float | None = None) -> int:
        cur = self.db.execute(
            "INSERT INTO media(path, kind, sha1, width, height, duration, fps, added, status) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (path, kind, sha1, width, height, duration, fps, time.time(), "pending"))
        self._invalidate()
        return int(cur.lastrowid)

    def complete_media(self, media_id: int) -> None:
        self.db.execute("UPDATE media SET status='complete' WHERE id=?", (media_id,))
        self._invalidate()

    def cleanup_pending(self) -> None:
        rows = self.db.execute("SELECT id FROM media WHERE status!='complete'").fetchall()
        for (mid,) in rows:
            self.remove_media(mid)
        if rows:
            self.db.commit()

    def remove_media(self, media_id: int) -> None:
        rows = self.db.execute("SELECT id, crop FROM segments WHERE media_id=?",
                               (media_id,)).fetchall()
        seg_ids = [r[0] for r in rows]
        if seg_ids:
            q = ",".join("?" * len(seg_ids))
            self.db.execute(f"DELETE FROM vectors WHERE seg_id IN ({q})", seg_ids)
        self.db.execute("DELETE FROM segments WHERE media_id=?", (media_id,))
        self.db.execute("DELETE FROM media WHERE id=?", (media_id,))
        for _, crop in rows:
            if crop:
                (self.crops / crop).unlink(missing_ok=True)
        self._invalidate()

    def add_segment(self, media_id: int, kind: str, label: str, t_start: float | None,
                    t_end: float | None, score: float, crop_bgr: np.ndarray, box,
                    t_best: float | None = None, frame_seg_id: int | None = None) -> int:
        cur = self.db.execute(
            "INSERT INTO segments(media_id, kind, label, t_start, t_end, score, crop, box, "
            "t_best, frame_seg_id) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (media_id, kind, label, t_start, t_end, float(score), "",
             json.dumps([float(x) for x in box]), t_best, frame_seg_id))
        seg_id = int(cur.lastrowid)
        side = FRAME_MAX_SIDE if kind == "frame" else CROP_MAX_SIDE
        quality = FRAME_JPEG_QUALITY if kind == "frame" else CROP_JPEG_QUALITY
        crop = _resize_max(crop_bgr, side)
        fname = f"{seg_id}.jpg"
        tmp = self.crops / f"{seg_id}.tmp.jpg"
        cv2.imwrite(str(tmp), crop, [cv2.IMWRITE_JPEG_QUALITY, quality])
        tmp.replace(self.crops / fname)
        self.db.execute("UPDATE segments SET crop=? WHERE id=?", (fname, seg_id))
        self._invalidate()
        return seg_id

    def add_vector(self, seg_id: int, space: str, vec: np.ndarray) -> None:
        if space not in VALID_SPACES:
            raise ValueError(f"espace inconnu: {space}")
        arr = np.asarray(vec, dtype=np.float32).reshape(-1)
        arr = arr / max(float(np.linalg.norm(arr)), 1e-12)
        q = np.clip(np.rint(arr * VECTOR_SCALE), -127, 127).astype(np.int8)
        self.db.execute(
            "INSERT OR REPLACE INTO vectors(seg_id, space, data) VALUES (?,?,?)",
            (seg_id, space, q.tobytes()))
        self._invalidate()

    def commit(self) -> None:
        with self._lock:
            self.db.commit()

    # --- lecture / cache -----------------------------------------------------
    def stats(self) -> dict:
        nseg = self.db.execute("SELECT COUNT(*) FROM segments").fetchone()[0]
        nvec = self.db.execute("SELECT COUNT(*) FROM vectors").fetchone()[0]
        kinds = {k: n for k, n in self.db.execute(
            "SELECT kind, COUNT(*) FROM segments GROUP BY kind")}
        spaces = {k: n for k, n in self.db.execute(
            "SELECT space, COUNT(*) FROM vectors GROUP BY space")}
        media_kinds = self.count_media()
        crops_n = len(list(self.crops.glob("*.jpg")))
        size = sum(p.stat().st_size for p in self.root.rglob("*") if p.is_file())
        return {
            "media": sum(media_kinds.values()),
            "images": media_kinds.get("image", 0),
            "videos": media_kinds.get("video", 0),
            "segments": nseg,
            "objects": kinds.get("object", 0),
            "frames": kinds.get("frame", 0),
            "vectors": nvec,
            "spaces": spaces,
            "crops": crops_n,
            "size_mb": round(size / 1e6, 2),
        }

    def _meta_dim(self) -> int:
        try:
            return int(self._meta("embedding_dim", EMBED_DIM) or EMBED_DIM)
        except ValueError:
            return EMBED_DIM

    def _load_vectors(self) -> dict[str, tuple[np.ndarray, np.ndarray]]:
        with self._lock:
            if self._vectors_cache is not None:
                return self._vectors_cache
            rows = self.db.execute(
                "SELECT seg_id, space, data FROM vectors ORDER BY space, seg_id").fetchall()
            by_space: dict[str, list[tuple[int, bytes]]] = {}
            for seg_id, space, data in rows:
                by_space.setdefault(space, []).append((seg_id, data))
            cache: dict[str, tuple[np.ndarray, np.ndarray]] = {}
            for space, items in by_space.items():
                ids = np.asarray([i for i, _ in items], dtype=np.int64)
                first_len = len(items[0][1])
                meta_dim = self._meta("embedding_dim")
                if meta_dim is not None:
                    dim = int(meta_dim)
                    is_int8 = first_len == dim
                else:
                    # Sans dimension stockée (tests/fixtures) : un blob ≤ 1024
                    # octets ne peut être qu'en int8 pour nos dimensions usuelles ;
                    # les anciens blobs float16 de 768 dims font 1536 octets.
                    is_int8 = first_len <= 1024
                if is_int8:
                    mat = np.stack([
                        np.frombuffer(d, dtype=np.int8).astype(np.float32)
                        for _, d in items]) / VECTOR_SCALE
                else:
                    mat = np.stack([
                        np.frombuffer(d, dtype=np.float16).astype(np.float32)
                        for _, d in items])
                norms = np.linalg.norm(mat, axis=1, keepdims=True)
                mat = mat / np.maximum(norms, 1e-12)
                cache[space] = (ids, mat)
            self._vectors_cache = cache
            return cache

    def _load_segments(self) -> dict[int, dict]:
        with self._lock:
            if self._segments_cache is not None:
                return self._segments_cache
            rows = self.db.execute(
                "SELECT s.id, s.media_id, s.kind, s.label, s.t_start, s.t_end, s.score, "
                "s.crop, s.box, s.t_best, s.frame_seg_id, m.path, m.kind, m.duration, "
                "m.width, m.height, m.added FROM segments s JOIN media m ON m.id=s.media_id"
            ).fetchall()
            segs: dict[int, dict] = {}
            for r in rows:
                try:
                    box = json.loads(r[8]) if r[8] else []
                except (ValueError, TypeError):
                    box = []
                segs[r[0]] = {
                    "seg_id": r[0], "media_id": r[1], "kind": r[2], "label": r[3],
                    "t_start": r[4], "t_end": r[5], "det_score": r[6], "crop": r[7],
                    "box": box, "t_best": r[9], "frame_seg_id": r[10],
                    "media_path": r[11], "media_kind": r[12], "duration": r[13],
                    "width": r[14], "height": r[15], "added": r[16],
                }
            self._segments_cache = segs
            return segs

    def _record(self, seg: dict, score: float, space_score: float, space: str) -> dict:
        out = dict(seg)
        out["space"] = space
        out["score"] = float(score)
        out["space_score"] = float(space_score)
        return out

    # --- recherche -----------------------------------------------------------
    def search(self, qvec: np.ndarray, top_k: int = 20, *,
               spaces: tuple[str, ...] | list[str] | None = None,
               fusion: str = "context",
               weights: dict | None = None,
               dedup: bool = True,
               dedup_gap: float = DEDUP_GAP,
               max_per_media: int | None = DEFAULT_MAX_PER_MEDIA,
               media_kind: str | None = None,
               kind: str | None = None,
               label: str | None = None,
               sort: str = "relevance",
               temporal_agg: str | None = None,
               temporal_window: float | None = None,
               with_total: bool = False):
        """Recherche top-k avec fusion objet/frame optionnelle et dédoublonnage.

        Par défaut, ``max_per_media=1`` diversifie les résultats (un extrait par
        média) ; passer ``None`` pour autoriser plusieurs segments d'une vidéo.

        fusion:
          - "max"      : cosinus brut par segment (max si plusieurs espaces)
          - "weighted" : poids par espace (weights={"object": w, "frame": w})
          - "context"  : objet = w_object*cos_objet + w_context*cos_frame_parent,
                         frame = w_frame*cos_frame
          - "rrf"      : Reciprocal Rank Fusion (k=60) pondérée par espace
          - "zscore"   : z-score par espace puis poids
        """
        if top_k <= 0:
            return ([], 0) if with_total else []
        if sort not in ("relevance", "recent", "name"):
            raise ValueError(f"tri inconnu: {sort!r}")
        if fusion not in ("max", "weighted", "context", "rrf", "zscore"):
            raise ValueError(f"fusion inconnue: {fusion!r}")
        agg = TEMPORAL_AGG if temporal_agg is None else str(temporal_agg)
        if agg not in ("none", "gauss"):
            raise ValueError(f"agrégation temporelle inconnue: {agg!r}")
        q = np.asarray(qvec, dtype=np.float32).reshape(-1)
        norm = float(np.linalg.norm(q))
        if norm < 1e-12:
            return ([], 0) if with_total else []
        q = q / norm
        spaces = tuple(spaces) if spaces else VALID_SPACES
        invalid = [sp for sp in spaces if sp not in VALID_SPACES]
        if invalid:
            raise ValueError(f"espace inconnu: {invalid[0]!r}")
        weights = dict(weights or {})
        cache = self._load_vectors()
        segs = self._load_segments()

        raw: dict[str, np.ndarray] = {}
        ids_by_space: dict[str, np.ndarray] = {}
        for sp in spaces:
            if sp not in cache:
                continue
            ids, mat = cache[sp]
            if mat.shape[1] != q.shape[0]:
                raise ValueError(
                    f"Dimension de requête {q.shape[0]} != index {mat.shape[1]}")
            ids_by_space[sp] = ids
            raw[sp] = mat @ q

        # Agrégation temporelle : les scores bruts des frames vidéo sont lissés
        # avant la fusion contexte / le classement. Le cache de vecteurs n'est
        # jamais modifié.
        if agg != "none" and "frame" in raw:
            win = TEMPORAL_WINDOW if temporal_window is None else float(temporal_window)
            kernels = self._temporal_kernels(
                ids_by_space["frame"], segs, win, TEMPORAL_SIGMA)
            smoothed = raw["frame"].copy()
            for positions, kw in kernels:
                smoothed[positions] = kw @ smoothed[positions]
            raw["frame"] = smoothed

        # masque de filtres (média, type de segment, label) par espace
        masks: dict[str, np.ndarray] = {}
        for sp, ids in ids_by_space.items():
            mask = np.ones(len(ids), dtype=bool)
            for i, seg_id in enumerate(ids):
                sg = segs.get(int(seg_id))
                if sg is None:
                    mask[i] = False
                    continue
                if media_kind and sg["media_kind"] != media_kind:
                    mask[i] = False
                elif kind and sg["kind"] != kind:
                    mask[i] = False
                elif label and sg["label"] != label:
                    mask[i] = False
            masks[sp] = mask

        def w(sp: str, default: float = 1.0) -> float:
            return float(weights.get(sp, default))

        scored: dict[int, tuple[float, float, str]] = {}

        if fusion == "rrf":
            for sp in ids_by_space:
                ids = ids_by_space[sp][masks[sp]]
                scores = raw[sp][masks[sp]]
                order = sorted(range(len(ids)), key=lambda i: (-float(scores[i]), int(ids[i])))
                ww = w(sp)
                for rank, pos in enumerate(order, 1):
                    sid = int(ids[pos])
                    val = ww / (60.0 + rank)
                    if sid not in scored or val > scored[sid][0]:
                        scored[sid] = (val, float(scores[pos]), sp)
        elif fusion == "zscore":
            for sp in ids_by_space:
                all_scores = raw[sp]
                mu = float(np.mean(all_scores)) if len(all_scores) else 0.0
                sd = float(np.std(all_scores)) or 1.0
                ids = ids_by_space[sp][masks[sp]]
                scores = raw[sp][masks[sp]]
                z = (scores - mu) / sd * w(sp)
                for sid, val, s in zip(ids, z, scores):
                    sid = int(sid)
                    if sid not in scored or float(val) > scored[sid][0]:
                        scored[sid] = (float(val), float(s), sp)
        elif fusion == "context":
            frame_scores: dict[int, float] = {}
            if "frame" in raw:
                for sid, s in zip(ids_by_space["frame"], raw["frame"]):
                    frame_scores[int(sid)] = float(s)
            w_obj = w("object", 0.6)
            w_ctx = w("context", 0.4)
            w_frame = w("frame", 1.0)
            for sp in ids_by_space:
                ids = ids_by_space[sp][masks[sp]]
                scores = raw[sp][masks[sp]]
                for sid, s in zip(ids, scores):
                    sid = int(sid)
                    s = float(s)
                    if sp == "object":
                        sg = segs.get(sid)
                        parent = sg.get("frame_seg_id") if sg else None
                        ctx = frame_scores.get(int(parent), s) if parent is not None else s
                        val = w_obj * s + w_ctx * ctx
                    else:
                        val = w_frame * s
                    if sid not in scored or val > scored[sid][0]:
                        scored[sid] = (val, s, sp)
        else:
            for sp in ids_by_space:
                ids = ids_by_space[sp][masks[sp]]
                scores = raw[sp][masks[sp]]
                factor = 1.0 if fusion == "max" else w(sp)
                for sid, s in zip(ids, scores):
                    sid = int(sid)
                    val = float(s) * factor
                    if sid not in scored or val > scored[sid][0]:
                        scored[sid] = (val, float(s), sp)

        order = sorted(scored.items(), key=lambda kv: (-kv[1][0], kv[0]))
        if not dedup:
            out = [self._record(segs[sid], val, raws, sp)
                   for sid, (val, raws, sp) in order if sid in segs]
        else:
            kept: list[dict] = []
            per_media: dict[int, list[tuple[float, float] | None]] = {}
            for sid, (val, raws, sp) in order:
                sg = segs.get(sid)
                if sg is None:
                    continue
                mid = sg["media_id"]
                if max_per_media is not None and len(per_media.get(mid, [])) >= max_per_media:
                    continue
                if sg["media_kind"] == "image":
                    if per_media.get(mid):
                        continue
                    interval = None
                else:
                    t0 = sg["t_start"] if sg["t_start"] is not None else -1.0
                    t1 = sg["t_end"] if sg["t_end"] is not None else t0
                    interval = (min(t0, t1), max(t0, t1))
                    dup = False
                    for other in per_media.get(mid, []):
                        if other is None:
                            dup = True
                            break
                        if (interval[0] - dedup_gap <= other[1]
                                and other[0] - dedup_gap <= interval[1]):
                            dup = True
                            break
                    if dup:
                        continue
                kept.append(self._record(sg, val, raws, sp))
                per_media.setdefault(mid, []).append(interval)
            out = kept

        total = len(out)
        if sort == "recent":
            out.sort(key=lambda r: (-(r.get("added") or 0), -r["score"], r["seg_id"]))
        elif sort == "name":
            out.sort(key=lambda r: (str(r.get("media_path", "")).lower(),
                                    -r["score"], r["seg_id"]))
        result = out[:top_k]
        return (result, total) if with_total else result

    def label_facets(self, limit: int = 30) -> list[dict]:
        with self._lock:
            rows = self.db.execute(
                "SELECT label, COUNT(*) FROM segments WHERE kind='object' "
                "GROUP BY label ORDER BY COUNT(*) DESC, label").fetchall()
        return [{"id": r[0], "count": int(r[1])} for r in rows[:limit]]


class Indexer:
    """Parcourt un dossier mixte (images + vidéos) et remplit l'index."""

    def __init__(self, index: Index, embedder: Embedder, detector: Detector,
                 sample_fps: float = SAMPLE_FPS, max_frames: int | None = None,
                 scene_cuts: bool = SCENE_CUTS):
        self.index = index
        self.embedder = embedder
        self.detector = detector
        self.sample_fps = float(sample_fps)
        self.max_frames = max_frames
        self.scene_cuts = scene_cuts
        # (seg_id, image, space)
        self._pending: list[tuple[int, np.ndarray, str]] = []
        self._active_seg_ids: list[int] = []

    # --- embeddings différés ------------------------------------------------
    def _flush(self) -> None:
        if not self._pending:
            return
        ids = [i for i, _, _ in self._pending]
        imgs = [im for _, im, _ in self._pending]
        spaces = [sp for _, _, sp in self._pending]
        vecs = self.embedder.embed_images(imgs)
        for i, sp, v in zip(ids, spaces, vecs):
            self.index.add_vector(i, sp, v)
        self._pending = []

    def _queue(self, seg_id: int, img: np.ndarray, space: str) -> None:
        self._pending.append((seg_id, img, space))
        if len(self._pending) >= 16:
            self._flush()

    def _begin_active(self) -> None:
        self._pending = []
        self._active_seg_ids = []

    def _rollback_active(self) -> None:
        self.index.db.rollback()
        for sid in self._active_seg_ids:
            (self.index.crops / f"{sid}.jpg").unlink(missing_ok=True)
        self._begin_active()

    def _add_object(self, media_id: int, label: str, score: float, box,
                    t0: float | None, t1: float | None, crop: np.ndarray,
                    t_best: float | None = None,
                    frame_seg_id: int | None = None) -> int:
        crop = _resize_max(crop, CROP_MAX_SIDE)
        seg_id = self.index.add_segment(
            media_id, "object", label, t0, t1, score, crop, box,
            t_best=t_best, frame_seg_id=frame_seg_id)
        self._active_seg_ids.append(seg_id)
        self._queue(seg_id, crop, "object")
        return seg_id

    def _add_frame(self, media_id: int, t: float | None, frame: np.ndarray) -> int:
        thumb = _resize_max(frame, FRAME_MAX_SIDE)
        seg_id = self.index.add_segment(
            media_id, "frame", "scene", t, t, 1.0, thumb, (0, 0, 0, 0), t_best=t)
        self._active_seg_ids.append(seg_id)
        self._queue(seg_id, thumb, "frame")
        return seg_id

    # --- médias --------------------------------------------------------------
    def _index_image(self, path: Path, rel: str, sha1: str) -> bool:
        img = cv2.imread(str(path))
        if img is None:
            return False
        h, w = img.shape[:2]
        self._begin_active()
        try:
            media_id = self.index.add_media(rel, "image", sha1, w, h)
            frame_sid = self._add_frame(media_id, None, img)
            dets = self.detector.detect(img)
            for d in dets:
                crop = _crop_with_pad(img, d["box"])
                if crop.size:
                    self._add_object(media_id, d["label"], d["score"], d["box"],
                                     None, None, crop, t_best=None,
                                     frame_seg_id=frame_sid)
            self._flush()
            self.index.complete_media(media_id)
            self.index.commit()
            return True
        except Exception:
            self._rollback_active()
            raise

    def _emit_track(self, media_id: int, tr) -> None:
        if tr.best_crop is None:
            return
        if tr.hits < MIN_TRACK_HITS and tr.best_score < MIN_SINGLE_SCORE:
            return
        self._add_object(media_id, tr.label, tr.best_score, tr.best_box,
                         tr.t_start, tr.t_end, tr.best_crop,
                         t_best=tr.best_t, frame_seg_id=tr.best_frame_seg)

    def _consume_video_frames(self, rel: str, sha1: str, w: int, h: int,
                              duration: float | None, fps: float, frames) -> bool:
        self._begin_active()
        try:
            media_id = self.index.add_media(rel, "video", sha1, w, h, duration, fps)
            tracker = IoUTracker(max_gap=TRACK_MAX_GAP)
            sampled = 0
            try:
                for t, frame, is_cut in frames:
                    if self.max_frames is not None and sampled >= self.max_frames:
                        break
                    sampled += 1
                    if is_cut:
                        for tr in tracker.cut(t):
                            self._emit_track(media_id, tr)
                    frame_sid = self._add_frame(media_id, t, frame)
                    dets = self.detector.detect(frame)
                    done = tracker.update(dets, frame, t, frame_seg_id=frame_sid)
                    for tr in done:
                        self._emit_track(media_id, tr)
            finally:
                close = getattr(frames, "close", None)
                if close:
                    close()
            for tr in tracker.flush():
                self._emit_track(media_id, tr)
            self._flush()
            self.index.complete_media(media_id)
            self.index.commit()
            return True
        except Exception:
            self._rollback_active()
            raise

    def _index_video(self, path: Path, rel: str, sha1: str) -> bool:
        cap = cv2.VideoCapture(str(path))
        if not cap.isOpened():
            return False
        try:
            fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
            n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            duration = n / fps if fps else None
            step = max(int(round(fps / self.sample_fps)), 1)

            # Chemin rapide : ffmpeg décode (CUDA si possible) et ne transmet
            # que les frames échantillonnées (1 img/s + cuts), en MJPEG.
            if _ffmpeg_enabled():
                use_cuda = _use_ffmpeg_cuda(path)
                period = step / fps
                def _ffmpeg_selected():
                    for t, frame in _iter_ffmpeg_frames(
                            path, step, self.scene_cuts, use_cuda):
                        if self.scene_cuts:
                            phase = (t / period) % 1.0
                            is_cut = min(phase, 1.0 - phase) > 0.10
                        else:
                            is_cut = False
                        yield t, frame, is_cut
                try:
                    return self._consume_video_frames(
                        rel, sha1, w, h, duration, fps, _ffmpeg_selected())
                except _FFmpegError:
                    pass

            # Repli OpenCV (ffmpeg absent/indisponible ou échec de décodage).
            def _opencv_selected():
                prev_small = None
                last_sample_t = -1e9
                idx = 0
                while True:
                    ok, frame = cap.read()
                    if not ok:
                        break
                    t = idx / fps
                    small = None
                    if self.scene_cuts:
                        small = cv2.cvtColor(
                            cv2.resize(frame, (64, 36),
                                       interpolation=cv2.INTER_AREA),
                            cv2.COLOR_BGR2GRAY)
                    is_periodic = (idx % step == 0)
                    is_cut = False
                    if (self.scene_cuts and not is_periodic
                            and prev_small is not None
                            and (t - last_sample_t) >= SCENE_CUT_MIN_GAP
                            and small is not None):
                        diff = float(np.mean(cv2.absdiff(small, prev_small)))
                        if diff >= SCENE_CUT_THRESHOLD:
                            is_cut = True
                    if small is not None:
                        prev_small = small
                    if is_periodic or is_cut:
                        yield t, frame, is_cut
                    idx += 1

            return self._consume_video_frames(
                rel, sha1, w, h, duration, fps, _opencv_selected())
        finally:
            cap.release()

    def index_folder(self, folder: Path, corpus_root: Path | None = None,
                     progress=None) -> dict:
        folder = Path(folder)
        corpus_root = Path(corpus_root) if corpus_root else folder
        model_name = getattr(self.embedder, "model_name", "?")
        n_existing = self.index.db.execute("SELECT COUNT(*) FROM media").fetchone()[0]
        if n_existing:
            self.index.require_compatible(model_name)
        else:
            self.index.set_meta("schema_version", str(INDEX_SCHEMA_VERSION))
            self.index.set_meta("embedding_model", model_name)
            self.index.set_meta("embedding_dim", getattr(self.embedder, "dim", EMBED_DIM))
        self.index.cleanup_pending()
        self.index.set_meta("corpus_root", str(corpus_root.resolve()))
        self.index.set_meta("sample_fps", self.sample_fps)
        self.index.set_meta("created_at", time.strftime("%Y-%m-%dT%H:%M:%S"))
        stats = {"images": 0, "videos": 0, "skipped": 0, "errors": 0,
                 "errors_detail": []}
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
            existing_sha = self.index.media_by_sha1(sha1)
            if existing_sha and existing_sha["status"] == "complete":
                stats["skipped"] += 1
                if progress:
                    progress(i + 1, len(files), path.name)
                continue
            # même chemin mais contenu modifié : on remplace l'ancien média
            existing_path = self.index.media_by_path(rel)
            if existing_path and existing_path["sha1"] != sha1:
                self.index.remove_media(existing_path["id"])
                self.index.commit()
            try:
                if ext in IMAGE_EXT:
                    ok = self._index_image(path, rel, sha1)
                    if ok:
                        stats["images"] += 1
                    else:
                        stats["errors"] += 1
                        stats["errors_detail"].append(f"{rel}: illisible")
                else:
                    ok = self._index_video(path, rel, sha1)
                    if ok:
                        stats["videos"] += 1
                    else:
                        stats["errors"] += 1
                        stats["errors_detail"].append(f"{rel}: illisible")
            except Exception as exc:  # noqa: BLE001
                stats["errors"] += 1
                stats["errors_detail"].append(f"{rel}: {exc}")
                print(f"[WARN] {path.name}: {exc}")
            if progress:
                progress(i + 1, len(files), path.name)
        return stats


__all__ = ["Index", "Indexer", "IMAGE_EXT", "VIDEO_EXT", "MAX_TRACK_SECONDS"]
