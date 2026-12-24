"""Serveur web local : recherche, vignettes, médias (avec HTTP Range)."""
import json
import mimetypes
import os
import re
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from .config import CORPUS_DIR, INDEX_DIR, WEBUI_DIR
from .index import Index

_STATE: dict = {}


class Handler(BaseHTTPRequestHandler):
    server_version = "FindMe/0.1"

    def log_message(self, fmt, *args):  # silence
        pass

    # --- utilitaires -------------------------------------------------------
    def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def _file(self, path: Path, ctype: str | None = None):
        if not path.is_file():
            self._send(404, b"not found", "text/plain")
            return
        ctype = ctype or mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        self._send(200, path.read_bytes(), ctype)

    # --- routes ------------------------------------------------------------
    def do_GET(self):
        u = urlparse(self.path)
        p = unquote(u.path)
        if p in ("/", "/index.html"):
            return self._file(WEBUI_DIR / "index.html", "text/html; charset=utf-8")
        if p in ("/style.css", "/app.js"):
            ctype = "text/css; charset=utf-8" if p.endswith(".css") else "application/javascript; charset=utf-8"
            return self._file(WEBUI_DIR / p.lstrip("/"), ctype)
        if p == "/api/stats":
            return self._json(_STATE["stats"])
        if p == "/api/search":
            q = (parse_qs(u.query).get("q") or [""])[0].strip()
            top = int((parse_qs(u.query).get("top") or ["24"])[0])
            if not q:
                return self._json({"query": "", "results": [], "error": "Requête vide"})
            import time
            t0 = time.time()
            try:
                vec = _STATE["embedder"].embed_text([q])
            except Exception as exc:  # noqa: BLE001
                return self._json({"error": str(exc)}, code=500)
            res = _STATE["index"].search(vec, top_k=top)
            return self._json({"query": q, "ms": round((time.time() - t0) * 1000, 1),
                               "results": res})
        if p.startswith("/crop/"):
            seg = re.sub(r"[^0-9]", "", p[len("/crop/"):])
            return self._file(_STATE["index"].crops / f"{seg}.jpg", "image/jpeg")
        if p.startswith("/media/"):
            mid = re.sub(r"[^0-9]", "", p[len("/media/"):])
            row = _STATE["index"].db.execute("SELECT path FROM media WHERE id=?", (int(mid),)).fetchone()
            if not row:
                return self._send(404, b"not found", "text/plain")
            return self._serve_media(Path(_STATE["corpus"]) / row[0])
        if p == "/favicon.ico":
            return self._send(204, b"", "image/x-icon")
        self._send(404, b"not found", "text/plain")

    def _serve_media(self, path: Path):
        if not path.is_file():
            return self._send(404, b"not found", "text/plain")
        ctype = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        size = path.stat().st_size
        rng = self.headers.get("Range")
        if not rng:
            data = path.read_bytes()
            return self._send(200, data, ctype, {"Accept-Ranges": "bytes"})
        m = re.match(r"bytes=(\d*)-(\d*)", rng)
        if not m:
            return self._send(416, b"", "text/plain")
        start = int(m.group(1) or 0)
        end = int(m.group(2)) if m.group(2) else size - 1
        end = min(end, size - 1)
        if start > end:
            return self._send(416, b"", "text/plain")
        with path.open("rb") as f:
            f.seek(start)
            chunk = f.read(end - start + 1)
        self.send_response(206)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(len(chunk)))
        self.end_headers()
        self.wfile.write(chunk)


def serve(index_dir: Path = INDEX_DIR, host: str = "127.0.0.1", port: int = 8765,
          open_browser: bool = True, device: str = "cuda", corpus: Path | None = None):
    from .embed import Embedder

    index = Index(index_dir)
    _STATE["index"] = index
    _STATE["corpus"] = Path(corpus) if corpus else CORPUS_DIR
    _STATE["embedder"] = Embedder(device)
    _STATE["stats"] = index.stats()
    httpd = ThreadingHTTPServer((host, port), Handler)
    url = f"http://{host}:{port}/"
    print(f"Find-me → {url}  ({_STATE['stats']})")
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
        index.close()
