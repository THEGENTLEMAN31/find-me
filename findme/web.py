"""Serveur web local : recherche, vignettes, médias (HTTP Range/HEAD), API."""
from __future__ import annotations

import json
import mimetypes
import re
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from .confidence import assess_confidence
from .config import CORPUS_DIR, INDEX_DIR, WEBUI_DIR, __version__
from .index import Index
from .query import embed_query

_STATE: dict = {}
MAX_TOP = 100
MAX_QUERY_LEN = 300
WEIGHTS = {"object": 0.6, "context": 0.4, "frame": 1.0}
MIME_EXTRA = {
    ".webm": "video/webm", ".mkv": "video/x-matroska", ".avi": "video/x-msvideo",
    ".mov": "video/quicktime", ".mp4": "video/mp4", ".webp": "image/webp",
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
}
SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; media-src 'self'; "
        "style-src 'self'; script-src 'self'; connect-src 'self'; "
        "font-src 'self'; object-src 'none'; base-uri 'none'; "
        "frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
}


def _guess_type(path: Path) -> str:
    return (MIME_EXTRA.get(path.suffix.lower())
            or mimetypes.guess_type(str(path))[0] or "application/octet-stream")


def _stats_payload(index: Index) -> dict:
    stats = index.stats()
    labels = index.label_facets(limit=60)
    with index._lock:
        model = index._meta("embedding_model", "?")
    return {
        **stats,
        "labels": labels,
        "model": model,
    }



def _parse_box(raw) -> list[float]:
    try:
        box = json.loads(raw) if isinstance(raw, str) else raw
        return [float(x) for x in box] if box else []
    except (ValueError, TypeError):
        return []


def _frame_payload(index: Index, seg_id: int) -> dict | None:
    """Boîtes englobantes d'un segment et de la frame parente (image ou vidéo)."""
    row = index.db.execute(
        "SELECT s.id, s.media_id, s.kind, s.label, s.t_start, s.t_end, s.score, "
        "s.box, s.t_best, s.frame_seg_id, m.width, m.height, m.kind, m.path "
        "FROM segments s JOIN media m ON m.id=s.media_id WHERE s.id=?",
        (seg_id,)).fetchone()
    if not row:
        return None
    seg = {
        "seg_id": row[0], "media_id": row[1], "kind": row[2], "label": row[3],
        "t_start": row[4], "t_end": row[5], "det_score": row[6],
        "box": _parse_box(row[7]), "t_best": row[8], "frame_seg_id": row[9],
    }
    width, height, media_kind, media_path = row[10], row[11], row[12], row[13]
    frame_id = seg["seg_id"] if seg["kind"] == "frame" else seg["frame_seg_id"]
    frame = None
    if frame_id is not None:
        frow = index.db.execute(
            "SELECT id, t_start, t_end, t_best FROM segments WHERE id=?",
            (int(frame_id),)).fetchone()
        if frow:
            frame = {"seg_id": frow[0], "t_start": frow[1], "t_end": frow[2],
                     "t_best": frow[3]}
    # Toutes les boîtes d'objets associées à cette frame (ou au média pour une image).
    if frame_id is not None:
        rows = index.db.execute(
            "SELECT id, label, score, box, t_best, frame_seg_id FROM segments "
            "WHERE media_id=? AND kind='object' AND frame_seg_id=? "
            "ORDER BY score DESC, id", (seg["media_id"], int(frame_id))).fetchall()
    else:
        rows = index.db.execute(
            "SELECT id, label, score, box, t_best, frame_seg_id FROM segments "
            "WHERE media_id=? AND kind='object' ORDER BY score DESC, id",
            (seg["media_id"],)).fetchall()
    boxes = []
    for r in rows:
        box = _parse_box(r[3])
        if len(box) != 4:
            continue
        boxes.append({
            "seg_id": r[0], "label": r[1], "score": r[2], "box": box,
            "t_best": r[4], "selected": r[0] == seg_id,
        })
    return {
        "segment": seg, "frame": frame, "width": width, "height": height,
        "media_kind": media_kind, "media_path": media_path, "boxes": boxes,
    }

class Handler(BaseHTTPRequestHandler):
    server_version = f"FindMe/{__version__}"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # silence
        pass

    # --- réponse ------------------------------------------------------------
    def _is_head(self) -> bool:
        return self.command == "HEAD"

    def _write(self, data: bytes) -> None:
        if self._is_head():
            return
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None,
              cache: str = "no-store"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        for k, v in SECURITY_HEADERS.items():
            self.send_header(k, v)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self._write(body)

    def _json(self, obj, code: int = 200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._send(code, body, "application/json; charset=utf-8")

    def _file(self, path: Path, ctype: str | None = None,
              cache: str = "no-store"):
        if not path.is_file():
            return self._send(404, b"not found", "text/plain; charset=utf-8")
        ctype = ctype or _guess_type(path)
        self._send(200, path.read_bytes(), ctype, cache=cache)

    # --- HTTP Range / streaming ---------------------------------------------
    def _stream(self, path: Path, start: int, length: int) -> None:
        remaining = length
        with path.open("rb") as f:
            f.seek(start)
            while remaining > 0:
                chunk = f.read(min(65536, remaining))
                if not chunk:
                    break
                self._write(chunk)
                remaining -= len(chunk)

    def _serve_media(self, path: Path):
        if not path.is_file():
            return self._send(404, b"not found", "text/plain; charset=utf-8")
        ctype = _guess_type(path)
        size = path.stat().st_size
        rng = self.headers.get("Range")
        if not rng:
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(size))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Cache-Control", "private, max-age=3600")
            for k, v in SECURITY_HEADERS.items():
                self.send_header(k, v)
            self.end_headers()
            if not self._is_head():
                self._stream(path, 0, size)
            return
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", rng.strip())
        if not m or (not m.group(1) and not m.group(2)):
            return self._send(416, b"", "text/plain",
                              {"Content-Range": f"bytes */{size}"})
        if not m.group(1):  # suffixe : bytes=-N
            n = int(m.group(2))
            if n <= 0:
                return self._send(416, b"", "text/plain",
                                  {"Content-Range": f"bytes */{size}"})
            start = max(0, size - n)
            end = size - 1
        else:
            start = int(m.group(1))
            end = int(m.group(2)) if m.group(2) else size - 1
            if start >= size or start > end:
                return self._send(416, b"", "text/plain",
                                  {"Content-Range": f"bytes */{size}"})
            end = min(end, size - 1)
        length = end - start + 1
        self.send_response(206)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "private, max-age=3600")
        for k, v in SECURITY_HEADERS.items():
            self.send_header(k, v)
        self.end_headers()
        if not self._is_head():
            self._stream(path, start, length)

    # --- routes -------------------------------------------------------------
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        u = urlparse(self.path)
        p = unquote(u.path)
        if p in ("/", "/index.html"):
            return self._file(WEBUI_DIR / "index.html", "text/html; charset=utf-8")
        if p.startswith("/assets/"):
            rel = p[len("/assets/"):]
            target = (WEBUI_DIR / "assets" / rel).resolve()
            assets_root = (WEBUI_DIR / "assets").resolve()
            if not target.is_relative_to(assets_root):
                return self._send(403, b"forbidden", "text/plain")
            if target.is_file():
                return self._file(target, None,
                                  cache="public, max-age=31536000, immutable")
            return self._send(404, b"not found", "text/plain; charset=utf-8")
        if p == "/favicon.svg":
            return self._file(WEBUI_DIR / "favicon.svg", "image/svg+xml",
                              cache="public, max-age=86400")
        if p == "/api/stats":
            # Instantané calculé au démarrage du serveur : évite de recalculer
            # les facettes et la taille du dossier à chaque chargement de page
            # (et de bloquer une recherche concurrente derrière le verrou).
            payload = _STATE.get("stats")
            if payload is None:
                try:
                    with _STATE["lock"]:
                        payload = _stats_payload(_STATE["index"])
                        _STATE["stats"] = payload
                except Exception as exc:  # noqa: BLE001
                    return self._json({"error": str(exc)}, code=500)
            return self._json(payload)
        if p == "/api/search":
            return self._api_search(u.query)
        if p.startswith("/api/frame/"):
            seg = p[len("/api/frame/"):]
            if not seg.isdigit():
                return self._json({"error": "segment invalide"}, code=400)
            try:
                with _STATE["lock"]:
                    payload = _frame_payload(_STATE["index"], int(seg))
            except Exception as exc:  # noqa: BLE001
                return self._json({"error": str(exc)}, code=500)
            if payload is None:
                return self._json({"error": "segment introuvable"}, code=404)
            return self._json(payload)
        if p.startswith("/crop/"):
            seg = p[len("/crop/"):]
            if not seg.isdigit():
                return self._send(404, b"not found", "text/plain")
            return self._file(_STATE["index"].crops / f"{seg}.jpg", "image/jpeg",
                              cache="public, max-age=86400, immutable")
        if p.startswith("/media/"):
            mid = p[len("/media/"):]
            if not mid.isdigit():
                return self._send(404, b"not found", "text/plain")
            with _STATE["lock"]:
                row = _STATE["index"].db.execute(
                    "SELECT path FROM media WHERE id=?", (int(mid),)).fetchone()
            if not row:
                return self._send(404, b"not found", "text/plain")
            root = Path(_STATE["corpus"]).resolve()
            media_path = (root / row[0]).resolve()
            if not media_path.is_relative_to(root):
                return self._send(403, b"forbidden", "text/plain")
            return self._serve_media(media_path)
        if p == "/favicon.ico":
            return self._send(204, b"", "image/x-icon")
        self._send(404, b"not found", "text/plain; charset=utf-8")

    def _api_search(self, query_string: str) -> None:
        qs = parse_qs(query_string)
        q = (qs.get("q") or [""])[0].strip()
        if not q:
            return self._json({"error": "Requête vide"}, code=400)
        if len(q) > MAX_QUERY_LEN:
            return self._json({"error": f"Requête trop longue ({MAX_QUERY_LEN} caractères max)"},
                              code=400)
        try:
            top = int((qs.get("top") or ["24"])[0])
        except ValueError:
            return self._json({"error": "Paramètre top invalide"}, code=400)
        if top < 1 or top > MAX_TOP:
            return self._json({"error": f"top doit être compris entre 1 et {MAX_TOP}"},
                              code=400)
        media = (qs.get("media") or ["all"])[0]
        space = (qs.get("space") or ["all"])[0]
        sort = (qs.get("sort") or ["relevance"])[0]
        label = (qs.get("label") or [""])[0].strip()[:80]
        if media not in ("all", "image", "video"):
            return self._json({"error": "Filtre media invalide"}, code=400)
        if space not in ("all", "object", "frame"):
            return self._json({"error": "Filtre space invalide"}, code=400)
        if sort not in ("relevance", "recent", "name"):
            return self._json({"error": "Tri invalide"}, code=400)

        t0 = time.perf_counter()
        try:
            with _STATE["lock"]:
                t1 = time.perf_counter()
                vec, expansions = embed_query(_STATE["embedder"], q, expansion=True)
                t2 = time.perf_counter()
                results, total = _STATE["index"].search(
                    vec, top_k=top, fusion="context", weights=WEIGHTS,
                    media_kind=None if media == "all" else media,
                    kind=None if space == "all" else space,
                    label=label or None, sort=sort, with_total=True)
                t3 = time.perf_counter()
        except Exception as exc:  # noqa: BLE001
            return self._json({"error": str(exc)}, code=500)
        return self._json({
            "query": q,
            "expansions": expansions,
            "confidence": assess_confidence(results),
            "total": total,
            "count": len(results),
            "ms": round((t3 - t0) * 1000, 1),
            "timings": {"embed": round((t2 - t1) * 1000, 1),
                        "search": round((t3 - t2) * 1000, 1)},
            "filters": {"media": media, "space": space, "label": label,
                        "sort": sort, "top": top},
            "results": results,
        })


def _resolve_corpus(index: Index, corpus: Path | None) -> Path:
    if corpus is not None:
        return Path(corpus)
    with index._lock:
        stored = index._meta("corpus_root")
    return Path(stored) if stored else CORPUS_DIR


def serve(index_dir: Path = INDEX_DIR, host: str = "127.0.0.1", port: int = 8765,
          open_browser: bool = True, device: str = "cuda",
          corpus: Path | None = None):
    from .embed import Embedder

    if device == "auto":
        try:
            import torch
            device = "cuda" if torch.cuda.is_available() else "cpu"
        except ImportError:
            device = "cpu"
    index = Index(index_dir)
    if not index.compatible():
        print("[WARN] index produit avec un autre modèle/schéma : relancez `findme index --reset`")
    _STATE["index"] = index
    _STATE["corpus"] = _resolve_corpus(index, corpus)
    _STATE["embedder"] = Embedder(device)
    _STATE["lock"] = threading.RLock()
    _STATE["stats"] = _stats_payload(index)
    httpd = ThreadingHTTPServer((host, port), Handler)
    httpd.daemon_threads = True
    url = f"http://{host}:{port}/"
    print(f"Find-me → {url}  ({_STATE['stats']['media']} médias, "
          f"{_STATE['stats']['segments']} segments, corpus={_STATE['corpus']})")
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
        index.close()
