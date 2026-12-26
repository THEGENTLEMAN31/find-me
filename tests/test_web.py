"""Tests HTTP du serveur local (routes, validation, Range/HEAD, en-têtes)."""
import http.client
import json
from urllib.parse import urlparse

import pytest

from findme import web
from findme.config import CORPUS_DIR


def _req(base, method, path, headers=None):
    u = urlparse(base)
    conn = http.client.HTTPConnection(u.hostname, u.port, timeout=10)
    try:
        conn.request(method, path, headers=headers or {})
        resp = conn.getresponse()
        body = resp.read()
        return resp.status, {k.lower(): v for k, v in resp.getheaders()}, body
    finally:
        conn.close()


def _json(body):
    return json.loads(body.decode("utf-8"))


def test_static_files_and_security_headers(web_server):
    base, _, _ = web_server
    status, headers, body = _req(base, "GET", "/")
    assert status == 200
    assert "text/html" in headers["content-type"]
    assert b"Find-me" in body and b"/assets/" in body
    csp = headers["content-security-policy"]
    assert "default-src 'self'" in csp and "object-src 'none'" in csp
    assert "https://" not in csp and "http://" not in csp
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["referrer-policy"] == "no-referrer"
    assert headers["x-frame-options"] == "DENY"
    # le HTML référence des assets locaux hachés par Vite (JS + CSS + polices)
    import re
    assets = sorted(set(re.findall(r"/assets/[A-Za-z0-9_.-]+", body.decode())))
    assert assets and any(a.endswith(".js") for a in assets)
    assert any(a.endswith(".css") for a in assets)
    for path in assets:
        st, hd, bd = _req(base, "GET", path)
        assert st == 200 and bd
        if path.endswith(".js"):
            assert "javascript" in hd["content-type"]
        if path.endswith(".css"):
            assert "text/css" in hd["content-type"]
        assert "immutable" in hd["cache-control"]
    # CSS : polices auto-hébergées sous /assets/, aucune URL externe
    css_path = next(a for a in assets if a.endswith(".css"))
    css = _req(base, "GET", css_path)[2].decode()
    from urllib.parse import urljoin
    urls = re.findall(r"url\(([^)]+)\)", css)
    fonts = [u.strip("'\"") for u in urls if u.strip("'\"").endswith(".woff2")]
    assert len(fonts) >= 5  # Bricolage, Instrument Sans, IBM Plex Mono (latin/ext)
    for url in urls:
        assert not url.startswith(("http://", "https://", "//")), url
    for rel in fonts:
        font_path = urljoin(css_path, rel.strip("'\""))
        assert font_path.startswith("/assets/")
        st, hd, bd = _req(base, "GET", font_path)
        assert st == 200 and "font" in hd["content-type"] and bd[:4] == b"wOF2"
    # traversée hors de /assets/
    assert _req(base, "GET", "/assets/../app.py")[0] in (403, 404)
    assert _req(base, "GET", "/favicon.ico")[0] == 204
    assert _req(base, "GET", "/inconnu")[0] == 404


def test_head_requests_have_no_body(web_server):
    base, _, _ = web_server
    status, headers, body = _req(base, "HEAD", "/")
    assert status == 200 and body == b""
    assert int(headers["content-length"]) > 0
    status, headers, body = _req(base, "HEAD", "/api/stats")
    assert status == 200 and body == b""
    assert "application/json" in headers["content-type"]


def test_api_stats_payload(web_server):
    base, _, _ = web_server
    status, headers, body = _req(base, "GET", "/api/stats")
    assert status == 200
    data = _json(body)
    assert data["media"] == 3
    assert data["images"] == 2 and data["videos"] == 1
    assert data["spaces"] == {"frame": 3, "object": 3}
    assert data["model"] == "fake-siglip"
    labels = {f["id"]: f["count"] for f in data["labels"]}
    assert labels == {"car": 2, "dog": 1}
    assert headers["cache-control"] == "no-store"


def test_api_stats_uses_startup_snapshot(web_server, monkeypatch):
    base, _, _ = web_server
    # L'instantané est calculé au démarrage : une requête /api/stats ne doit
    # pas relancer les agrégats SQLite ni bloquer une recherche concurrente.
    import findme.web as web

    def boom(*args, **kwargs):  # pragma: no cover - ne doit pas être appelé
        raise AssertionError("_stats_payload ne doit pas être recalculé")

    monkeypatch.setattr(web, "_stats_payload", boom)
    status, headers, body = _req(base, "GET", "/api/stats")
    assert status == 200
    data = _json(body)
    assert data["media"] == 3
    assert headers["cache-control"] == "no-store"


@pytest.mark.parametrize("qs", [
    "", "?q=", "?q=%20%20",
])
def test_api_search_missing_query(web_server, qs):
    base, _, _ = web_server
    status, _, body = _req(base, "GET", "/api/search" + qs)
    assert status == 400 and "error" in _json(body)


def test_api_search_query_too_long(web_server):
    base, _, _ = web_server
    status, _, body = _req(base, "GET", "/api/search?q=" + "a" * 301)
    assert status == 400
    assert "trop longue" in _json(body)["error"]


@pytest.mark.parametrize("top", ["abc", "0", "-1", "101", "1.5"])
def test_api_search_invalid_top(web_server, top):
    base, _, _ = web_server
    status, _, body = _req(base, "GET", f"/api/search?q=chien&top={top}")
    assert status == 400
    assert "top" in _json(body)["error"]


@pytest.mark.parametrize("param,value", [
    ("media", "audio"), ("space", "autre"), ("sort", "aleatoire"),
])
def test_api_search_invalid_filters(web_server, param, value):
    base, _, _ = web_server
    status, _, body = _req(base, "GET", f"/api/search?q=chien&{param}={value}")
    assert status == 400 and "error" in _json(body)


def test_api_search_success_and_filters(web_server):
    base, _, _ = web_server
    status, _, body = _req(base, "GET", "/api/search?q=chien&top=5")
    assert status == 200
    data = _json(body)
    assert data["query"] == "chien"
    conf = data["confidence"]
    assert conf["level"] in ("normal", "low", "none")
    assert conf["top_score"] is not None and conf["threshold"] == 0.125
    assert data["count"] == len(data["results"]) <= 5
    assert data["total"] >= data["count"] > 0
    assert set(data["timings"]) == {"embed", "search"}
    assert data["ms"] >= 0
    top = data["results"][0]
    assert top["media_path"] == "images/a.jpg"
    assert top["media_kind"] == "image"
    assert "score" in top and "seg_id" in top
    assert data["filters"]["top"] == 5

    # filtre média vidéo
    _, _, body = _req(base, "GET", "/api/search?q=voiture&media=video")
    res = _json(body)["results"]
    assert res and all(r["media_kind"] == "video" for r in res)
    # filtre espace frame
    _, _, body = _req(base, "GET", "/api/search?q=chien&space=frame")
    res = _json(body)["results"]
    assert res and all(r["kind"] == "frame" for r in res)
    # filtre libellé
    _, _, body = _req(base, "GET", "/api/search?q=voiture&label=dog")
    res = _json(body)["results"]
    assert res and all(r["label"] == "dog" for r in res)
    # tri par nom
    _, _, body = _req(base, "GET", "/api/search?q=voiture&sort=name&top=20")
    names = [r["media_path"] for r in _json(body)["results"]]
    assert names == sorted(names)
    # top=1 respecte la limite
    _, _, body = _req(base, "GET", "/api/search?q=voiture&top=1")
    data = _json(body)
    assert data["count"] == 1 and data["total"] > 1


def test_api_frame_image_and_video(web_server):
    base, idx, _ = web_server
    # segment objet d'une image + frame parente + toutes les boîtes de la frame
    row = idx.db.execute(
        "SELECT id, frame_seg_id FROM segments WHERE label='dog'").fetchone()
    seg_id, frame_id = row
    status, headers, body = _req(base, "GET", f"/api/frame/{seg_id}")
    assert status == 200 and "application/json" in headers["content-type"]
    data = _json(body)
    assert data["segment"]["seg_id"] == seg_id
    assert data["segment"]["label"] == "dog"
    assert data["frame"]["seg_id"] == frame_id
    assert data["media_kind"] == "image"
    assert data["width"] == 64 and data["height"] == 64
    assert data["boxes"] and data["boxes"][0]["selected"] is True
    assert data["boxes"][0]["label"] == "dog"
    assert len(data["boxes"][0]["box"]) == 4

    # segment objet d'une vidéo : dates et frame parents exposées
    vrow = idx.db.execute(
        "SELECT id, frame_seg_id FROM segments WHERE media_id="
        "(SELECT id FROM media WHERE path='videos/v.mp4') AND kind='object'").fetchone()
    vseg, vframe = vrow
    status, _, body = _req(base, "GET", f"/api/frame/{vseg}")
    assert status == 200
    data = _json(body)
    assert data["media_kind"] == "video"
    assert data["segment"]["t_start"] == 4.0 and data["segment"]["t_end"] == 8.0
    assert data["frame"]["seg_id"] == vframe and data["frame"]["t_best"] == 5.0
    assert any(b["selected"] for b in data["boxes"])

    # frame elle-même : toutes les boîtes de la frame
    status, _, body = _req(base, "GET", f"/api/frame/{vframe}")
    assert status == 200
    data = _json(body)
    assert data["frame"]["seg_id"] == vframe
    assert data["boxes"] and all(not b["selected"] for b in data["boxes"])

    assert _req(base, "GET", "/api/frame/abc")[0] == 400
    assert _req(base, "GET", "/api/frame/99999")[0] == 404


def test_crop_route(web_server):
    base, idx, _ = web_server
    seg_id = idx.db.execute("SELECT id FROM segments LIMIT 1").fetchone()[0]
    status, headers, body = _req(base, "GET", f"/crop/{seg_id}")
    assert status == 200
    assert headers["content-type"] == "image/jpeg"
    assert "immutable" in headers["cache-control"]
    assert body[:2] == b"\xff\xd8"  # JPEG
    assert _req(base, "GET", "/crop/99999")[0] == 404
    assert _req(base, "GET", "/crop/abc")[0] == 404


def test_media_full_and_range_requests(web_server):
    base, idx, _ = web_server
    image_id = idx.db.execute(
        "SELECT id FROM media WHERE path='images/a.jpg'").fetchone()[0]
    video_id = idx.db.execute(
        "SELECT id FROM media WHERE path='videos/v.mp4'").fetchone()[0]
    status, headers, body = _req(base, "GET", f"/media/{image_id}")
    assert status == 200 and len(body) == 1024
    assert headers["accept-ranges"] == "bytes"
    assert headers["content-type"] == "image/jpeg"
    assert headers["cache-control"].startswith("private")

    # plage explicite
    status, headers, body = _req(
        base, "GET", f"/media/{image_id}", {"Range": "bytes=0-99"})
    assert status == 206 and len(body) == 100
    assert headers["content-range"] == "bytes 0-99/1024"
    assert body == bytes(range(256))[:100]

    # plage ouverte
    status, headers, body = _req(
        base, "GET", f"/media/{image_id}", {"Range": "bytes=1000-"})
    assert status == 206 and len(body) == 24
    assert headers["content-range"] == "bytes 1000-1023/1024"

    # plage suffixe (bytes=-500) : les 500 derniers octets
    status, headers, body = _req(
        base, "GET", f"/media/{image_id}", {"Range": "bytes=-500"})
    assert status == 206 and len(body) == 500
    assert headers["content-range"] == "bytes 524-1023/1024"
    full = (bytes(range(256)) * 4)
    assert body == full[-500:]

    # suffixe plus grand que le fichier -> tout le fichier
    status, headers, body = _req(
        base, "GET", f"/media/{image_id}", {"Range": "bytes=-9999"})
    assert status == 206 and len(body) == 1024
    assert headers["content-range"] == "bytes 0-1023/1024"

    # HEAD avec Range
    status, headers, body = _req(
        base, "HEAD", f"/media/{video_id}", {"Range": "bytes=0-9"})
    assert status == 206 and body == b""
    assert headers["content-type"] == "video/mp4"
    assert headers["content-length"] == "10"


@pytest.mark.parametrize("rng", [
    "bytes=2000-", "bytes=10-5", "bytes=-0", "octets=0-5", "bytes=-",
])
def test_media_invalid_ranges_return_416(web_server, rng):
    base, idx, _ = web_server
    image_id = idx.db.execute(
        "SELECT id FROM media WHERE path='images/a.jpg'").fetchone()[0]
    status, headers, body = _req(
        base, "GET", f"/media/{image_id}", {"Range": rng})
    assert status == 416
    assert headers["content-range"] == "bytes */1024"


def test_media_not_found_and_traversal(web_server):
    base, idx, corpus = web_server
    assert _req(base, "GET", "/media/99999")[0] == 404
    assert _req(base, "GET", "/media/abc")[0] == 404
    (corpus.parent / "secret.txt").write_bytes(b"secret")
    idx.db.execute(
        "INSERT INTO media(path,kind,sha1,width,height,added,status) "
        "VALUES('../secret.txt','image','sha-secret',1,1,0,'complete')")
    idx.db.commit()
    mid = idx.db.execute("SELECT id FROM media WHERE sha1='sha-secret'").fetchone()[0]
    status, _, _ = _req(base, "GET", f"/media/{mid}")
    assert status == 403


def test_resolve_corpus_precedence(tmp_path):
    from findme.index import Index
    idx = Index(tmp_path / "ix")
    idx.set_meta("corpus_root", str(tmp_path / "stored"))
    assert web._resolve_corpus(idx, None) == tmp_path / "stored"
    assert web._resolve_corpus(idx, tmp_path / "given") == tmp_path / "given"
    idx.reset()
    assert web._resolve_corpus(idx, None) == CORPUS_DIR
    idx.close()
