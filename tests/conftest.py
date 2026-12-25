"""Fixtures et faux embedder/détecteur pour les tests sans GPU ni modèle."""
from __future__ import annotations

import threading
from http.server import ThreadingHTTPServer

import cv2
import numpy as np
import pytest

from findme import web
from findme.index import Index


def unit(v) -> np.ndarray:
    arr = np.asarray(v, dtype=np.float32)
    return arr / max(float(np.linalg.norm(arr)), 1e-12)


class FakeEmbedder:
    """Embedding déterministe 4-D : mots-clés texte + couleur moyenne image."""

    model_name = "fake-siglip"
    dim = 4

    def __init__(self, fail: bool = False):
        self.fail = fail
        self.calls = 0

    def embed_text(self, texts):
        out = []
        for text in texts:
            t = text.lower()
            if "chien" in t:
                out.append(unit([1, 0, 0, 0]))
            elif "voiture" in t:
                out.append(unit([0, 1, 0, 0]))
            elif "vidéo" in t or "video" in t:
                out.append(unit([0, 0, 1, 0]))
            elif "rue" in t:
                out.append(unit([0, 0, 0, 1]))
            else:
                out.append(unit([0.5, 0.5, 0, 0]))
        return np.stack(out).astype(np.float32) if out else np.zeros((0, 4), np.float32)

    def embed_images(self, images):
        self.calls += 1
        if self.fail:
            raise RuntimeError("échec simulé")
        out = []
        for im in images:
            b, g, r = (float(x) for x in im.reshape(-1, 3).mean(axis=0))
            out.append(unit([max(r, 1) / 255, max(g, 1) / 255, max(b, 1) / 255, 0.5]))
        return np.stack(out).astype(np.float32) if out else np.zeros((0, 4), np.float32)


class FakeDetector:
    def __init__(self, dets=None):
        self.dets = dets

    def detect(self, img):
        if self.dets is not None:
            return list(self.dets)
        h, w = img.shape[:2]
        return [{"label": "person", "score": 0.95,
                 "box": (w * 0.2, h * 0.2, w * 0.8, h * 0.8)}]


def add_segment(index: Index, media_id: int, kind: str, label: str, vec,
                t0=None, t1=None, t_best=None, frame_seg_id=None,
                score: float = 1.0, box=(0, 0, 20, 20)) -> int:
    crop = np.full((24, 24, 3), 120, dtype=np.uint8)
    sid = index.add_segment(media_id, kind, label, t0, t1, score, crop, box,
                            t_best=t_best, frame_seg_id=frame_seg_id)
    index.add_vector(sid, "object" if kind == "object" else "frame", unit(vec))
    return sid


def add_media(index: Index, path: str, kind: str = "image", sha: str | None = None,
              duration=None) -> int:
    sha = sha or f"sha-{path}"
    return index.add_media(path, kind, sha, 64, 64, duration=duration, fps=25.0)


@pytest.fixture
def sample_index(tmp_path):
    """Index synthétique : 2 images + 1 vidéo, espaces object/frame réels."""
    idx = Index(tmp_path / "index")
    # image A : chien (objet) + scène
    a = add_media(idx, "images/a.jpg")
    a_frame = add_segment(idx, a, "frame", "scene", [0.9, 0.1, 0, 0])
    add_segment(idx, a, "object", "dog", [1, 0, 0, 0], frame_seg_id=a_frame)
    idx.complete_media(a)
    # image B : voiture (objet) + scène
    b = add_media(idx, "images/b.jpg", sha="sha-b")
    b_frame = add_segment(idx, b, "frame", "scene", [0.1, 0.9, 0, 0])
    add_segment(idx, b, "object", "car", [0, 1, 0, 0], frame_seg_id=b_frame)
    idx.complete_media(b)
    # vidéo : frames à 0/10/10.5 et deux pistes objet
    v = add_media(idx, "videos/v.mp4", kind="video", sha="sha-v", duration=20.0)
    vf0 = add_segment(idx, v, "frame", "scene", [0, 0, 1, 0], t0=0.0, t1=0.0, t_best=0.0)
    vf10 = add_segment(idx, v, "frame", "scene", [0, 0, 0.8, 0.2], t0=10.0, t1=10.0, t_best=10.0)
    vf10b = add_segment(idx, v, "frame", "scene", [0, 0, 0.7, 0.3], t0=10.5, t1=10.5, t_best=10.5)
    add_segment(idx, v, "object", "car", [0, 0.8, 0.2, 0], t0=4.0, t1=8.0, t_best=6.0,
                frame_seg_id=vf10)
    add_segment(idx, v, "object", "person", [0, 0, 0, 1], t0=1.0, t1=3.0, t_best=2.0,
                frame_seg_id=vf0)
    idx.complete_media(v)
    idx.set_meta("schema_version", "2")
    idx.set_meta("embedding_model", "fake-siglip")
    idx.commit()
    yield idx
    idx.close()


@pytest.fixture
def web_server(tmp_path):
    """Serveur HTTP réel sur port éphémère avec index synthétique et corpus local."""
    corpus = tmp_path / "corpus"
    (corpus / "images").mkdir(parents=True)
    (corpus / "images" / "a.jpg").write_bytes(bytes(range(256)) * 4)
    (corpus / "videos").mkdir(parents=True)
    (corpus / "videos" / "v.mp4").write_bytes(b"0123456789" * 100)

    idx = Index(tmp_path / "index")
    a = add_media(idx, "images/a.jpg", sha="sha-a")
    af = add_segment(idx, a, "frame", "scene", [1, 0, 0, 0])
    add_segment(idx, a, "object", "dog", [1, 0, 0, 0], frame_seg_id=af)
    idx.complete_media(a)
    b = add_media(idx, "images/b.jpg", sha="sha-b")
    bf = add_segment(idx, b, "frame", "scene", [0, 1, 0, 0])
    add_segment(idx, b, "object", "car", [0, 1, 0, 0], frame_seg_id=bf)
    idx.complete_media(b)
    v = add_media(idx, "videos/v.mp4", kind="video", sha="sha-v", duration=20.0)
    vf = add_segment(idx, v, "frame", "scene", [0, 0, 1, 0], t0=5.0, t1=5.0, t_best=5.0)
    add_segment(idx, v, "object", "car", [0, 0.9, 0.1, 0], t0=4.0, t1=8.0, t_best=6.0,
                frame_seg_id=vf)
    idx.complete_media(v)
    idx.set_meta("schema_version", "2")
    idx.set_meta("embedding_model", "fake-siglip")
    idx.set_meta("corpus_root", str(corpus))
    idx.commit()

    web._STATE.clear()
    web._STATE.update({
        "index": idx,
        "corpus": corpus,
        "embedder": FakeEmbedder(),
        "lock": threading.RLock(),
        "stats": web._stats_payload(idx),
    })
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), web.Handler)
    httpd.daemon_threads = True
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    host, port = httpd.server_address[:2]
    yield f"http://{host}:{port}", idx, corpus
    httpd.shutdown()
    httpd.server_close()
    idx.close()
    web._STATE.clear()
