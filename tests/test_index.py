"""Tests de l'index SQLite, des espaces, de la fusion et du dédoublonnage."""
import sqlite3

import numpy as np
import pytest

from findme.index import Index, Indexer, _crop_with_pad, _resize_max
from tests.conftest import (FakeDetector, FakeEmbedder, add_media,
                            add_segment)


def _paths(results):
    return [r["media_path"] for r in results]


# --- schéma / méta ----------------------------------------------------------->
def test_new_index_meta_and_reset(tmp_path):
    idx = Index(tmp_path / "ix")
    assert idx._meta("schema_version") == "3"
    assert idx.stats()["media"] == 0
    add_media(idx, "images/x.jpg")
    idx.reset()
    assert idx.stats()["media"] == 0
    assert idx._meta("schema_version") == "3"
    assert idx.db.execute("SELECT COUNT(*) FROM meta").fetchone()[0] == 1
    idx.close()


def test_vectors_are_stored_int8(tmp_path):
    idx = Index(tmp_path / "ix")
    mid = add_media(idx, "images/a.jpg")
    sid = add_segment(idx, mid, "object", "dog", [1, 0, 0, 0])
    raw, = idx.db.execute(
        "SELECT data FROM vectors WHERE seg_id=? AND space='object'", (sid,)).fetchone()
    assert len(raw) == 4  # 4 dimensions x 1 octet int8
    assert np.frombuffer(raw, dtype=np.int8).tolist() == [127, 0, 0, 0]
    idx.close()


def test_compatible_rejects_other_model(sample_index):
    assert sample_index.compatible("fake-siglip")
    assert not sample_index.compatible("autre-modele")
    with pytest.raises(ValueError):
        sample_index.require_compatible("autre-modele")


def test_migrates_legacy_schema(tmp_path):
    root = tmp_path / "legacy"
    root.mkdir()
    db = sqlite3.connect(root / "findme.db")
    db.executescript("""
        CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE media(id INTEGER PRIMARY KEY, path TEXT UNIQUE, kind TEXT,
            sha1 TEXT UNIQUE, width INTEGER, height INTEGER, duration REAL,
            fps REAL, added REAL);
        CREATE TABLE segments(id INTEGER PRIMARY KEY, media_id INTEGER, kind TEXT,
            label TEXT, t_start REAL, t_end REAL, score REAL, crop TEXT, box TEXT);
        CREATE TABLE vectors(seg_id INTEGER, space TEXT, data BLOB,
            PRIMARY KEY(seg_id, space));
        INSERT INTO media(path,kind,sha1,width,height,duration,fps,added)
            VALUES('images/old.jpg','image','old',10,10,NULL,NULL,1.0);
        INSERT INTO segments(media_id,kind,label,t_start,t_end,score,crop,box)
            VALUES(1,'object','dog',NULL,NULL,0.9,'','[]');
        INSERT INTO vectors VALUES(1,'object',X'0000');
    """)
    db.commit()
    db.close()
    idx = Index(root)
    cols = {r[1] for r in idx.db.execute("PRAGMA table_info(segments)")}
    assert {"t_best", "frame_seg_id"} <= cols
    mcols = {r[1] for r in idx.db.execute("PRAGMA table_info(media)")}
    assert "status" in mcols
    assert idx._meta("schema_version") == "1"
    assert idx._meta("embedding_model") == "legacy"
    assert not idx.compatible("fake-siglip")
    idx.close()


def test_add_segment_crop_and_vector_validation(sample_index):
    sid = add_segment(sample_index, 1, "object", "dog", [1, 0, 0, 0])
    row = sample_index.db.execute(
        "SELECT crop, box FROM segments WHERE id=?", (sid,)).fetchone()
    assert row[0] == f"{sid}.jpg"
    assert (sample_index.crops / f"{sid}.jpg").is_file()
    with pytest.raises(ValueError):
        sample_index.add_vector(sid, "inconnu", np.zeros(4, np.float32))
    with pytest.raises(ValueError):
        sample_index.search(np.ones(4), fusion="bogus")
    with pytest.raises(ValueError):
        sample_index.search(np.ones(4), sort="bogus")
    with pytest.raises(ValueError):
        sample_index.search(np.ones(4), spaces=("inconnu",))


def test_add_media_lookups_and_pending_cleanup(tmp_path):
    idx = Index(tmp_path / "ix")
    mid = add_media(idx, "images/p.jpg", sha="abc")
    assert idx.has_media("abc") is False  # status pending
    assert idx.media_by_sha1("abc")["id"] == mid
    assert idx.media_by_path("images/p.jpg")["id"] == mid
    idx.complete_media(mid)
    assert idx.has_media("abc") is True
    add_media(idx, "images/q.jpg", sha="def")
    assert idx.stats()["media"] == 2
    idx.cleanup_pending()
    assert idx.stats()["media"] == 1
    assert idx.media_by_path("images/q.jpg") is None
    idx.close()


def test_remove_media_removes_vectors_crops(tmp_path):
    idx = Index(tmp_path / "ix")
    mid = add_media(idx, "images/r.jpg")
    sid = add_segment(idx, mid, "frame", "scene", [1, 0, 0, 0])
    idx.remove_media(mid)
    assert idx.stats()["segments"] == 0
    assert idx.db.execute("SELECT COUNT(*) FROM vectors").fetchone()[0] == 0
    assert not (idx.crops / f"{sid}.jpg").exists()
    idx.close()


# --- espaces et fusion -------------------------------------------------------
def test_object_and_frame_spaces_are_distinct(sample_index):
    assert sample_index.stats()["spaces"] == {"frame": 5, "object": 4}
    q_dog = np.array([1, 0, 0, 0], dtype=np.float32)
    res = sample_index.search(q_dog, top_k=10, spaces=("object",), fusion="max")
    assert res and all(r["space"] == "object" for r in res)
    top = res[0]
    assert top["media_path"] == "images/a.jpg" and top["kind"] == "object"
    assert top["label"] == "dog" and abs(top["score"] - 1.0) < 1e-5
    res_frame = sample_index.search(q_dog, top_k=10, spaces=("frame",), fusion="max")
    assert res_frame and all(r["space"] == "frame" for r in res_frame)
    assert res_frame[0]["kind"] == "frame"


def test_context_fusion_uses_parent_frame(sample_index):
    # Requête alignée sur la frame de la vidéo à 10 s (vf10), pas sur l'objet.
    q = np.array([0, 0, 0.8, 0.2], dtype=np.float32)
    res = sample_index.search(q, top_k=10, fusion="context", dedup=False,
                              weights={"object": 0.6, "context": 0.4, "frame": 1.0})
    obj = [r for r in res if r["media_path"] == "videos/v.mp4" and r["kind"] == "object"]
    assert obj
    # l'objet 'car' a pour parent vf10 : son score contextuel = 0.6*cos + 0.4*1.0
    assert obj[0]["label"] == "car"
    assert obj[0]["score"] > obj[0]["space_score"]


def test_weighted_and_max_fusion(sample_index):
    q = np.array([0, 1, 0, 0], dtype=np.float32)
    r_max = sample_index.search(q, top_k=3, fusion="max", dedup=False)
    r_w = sample_index.search(q, top_k=3, fusion="weighted",
                              weights={"object": 0.5, "frame": 0.25}, dedup=False)
    assert r_max and r_w
    assert r_max[0]["score"] > r_w[0]["score"]
    assert abs(r_w[0]["score"] - 0.5) < 1e-5


def test_rrf_and_zscore_fusion(sample_index):
    q = np.array([1, 0, 0, 0], dtype=np.float32)
    rrf = sample_index.search(q, top_k=5, fusion="rrf")
    z = sample_index.search(q, top_k=5, fusion="zscore")
    assert rrf and z and len(rrf) <= 5 and len(z) <= 5
    assert all("score" in r and "space_score" in r for r in rrf + z)
    # RRF : premier score = 1/(60+1) pour le meilleur espace
    assert 0 < rrf[0]["score"] < 0.02


def test_dedup_images_one_per_media(sample_index):
    q = np.array([1, 0, 0, 0], dtype=np.float32)
    res = sample_index.search(q, top_k=10, fusion="max", dedup=True)
    paths = _paths(res)
    # l'image A a une frame et un objet chien : un seul résultat conservé
    assert sum(1 for p in paths if p == "images/a.jpg") == 1
    raw = sample_index.search(q, top_k=10, fusion="max", dedup=False)
    assert sum(1 for r in raw if r["media_path"] == "images/a.jpg") == 2


def test_dedup_video_merges_close_intervals(sample_index):
    # requête proche de vf10 et vf10b (frames à 10 et 10,5) + objet car 4-8
    q = np.array([0, 0, 0.75, 0.25], dtype=np.float32)
    res = sample_index.search(q, top_k=10, fusion="max", dedup=True,
                              max_per_media=None, spaces=("frame",))
    v_res = [r for r in res if r["media_path"] == "videos/v.mp4"]
    near_10 = [r for r in v_res if 9.0 <= r["t_start"] <= 11.0]
    assert len(near_10) == 1  # 10 s et 10,5 s fusionnés (≤ 2 s)
    assert any(r["t_start"] == 0.0 for r in v_res)  # trop loin pour fusionner
    q2 = np.array([0, 0.8, 0.2, 0], dtype=np.float32)
    res2 = sample_index.search(q2, top_k=10, fusion="max", dedup=True,
                               max_per_media=None)
    v_res2 = [r for r in res2 if r["media_path"] == "videos/v.mp4"]
    # frames à 0/10/10.5 et objets 1-3 / 4-8 : les segments >2s d'écart restent
    assert len(v_res2) >= 2
    res3 = sample_index.search(q2, top_k=10, fusion="max", dedup=True,
                               max_per_media=None, dedup_gap=100.0)
    assert sum(1 for r in res3 if r["media_path"] == "videos/v.mp4") == 1


def test_max_per_media_and_total(sample_index):
    q = np.array([0, 1, 0, 0], dtype=np.float32)
    res, total = sample_index.search(q, top_k=2, fusion="max", dedup=False,
                                     media_kind="video", with_total=True)
    assert len(res) == 2 and total > 2
    res1 = sample_index.search(q, top_k=10, fusion="max", dedup=True,
                               max_per_media=1)
    assert sum(1 for r in res1 if r["media_path"] == "videos/v.mp4") == 1
    # par défaut, un seul extrait par média (diversification D-007)
    res_default = sample_index.search(q, top_k=10, fusion="max", dedup=True)
    assert sum(1 for r in res_default if r["media_path"] == "videos/v.mp4") == 1


def test_filters_label_kind_media_and_sort(sample_index):
    q = np.array([0, 1, 0, 0], dtype=np.float32)
    res = sample_index.search(q, top_k=10, fusion="max", label="car")
    assert res and all(r["label"] == "car" for r in res)
    res_kind = sample_index.search(q, top_k=10, fusion="max", kind="frame")
    assert res_kind and all(r["kind"] == "frame" for r in res_kind)
    res_vid = sample_index.search(q, top_k=10, fusion="max", media_kind="video")
    assert res_vid and all(r["media_kind"] == "video" for r in res_vid)
    res_none = sample_index.search(q, top_k=10, fusion="max", label="inexistant")
    assert res_none == []
    by_name = sample_index.search(q, top_k=10, fusion="max", dedup=False, sort="name")
    names = [r["media_path"] for r in by_name]
    assert names == sorted(names)
    by_recent = sample_index.search(q, top_k=10, fusion="max", dedup=False, sort="recent")
    assert by_recent


def test_search_edge_cases(sample_index):
    assert sample_index.search(np.zeros(4), top_k=5) == []
    assert sample_index.search(np.zeros(4), top_k=5, with_total=True) == ([], 0)
    assert sample_index.search(np.ones(4), top_k=0) == []
    with pytest.raises(ValueError):
        sample_index.search(np.ones(3), top_k=5)
    assert sample_index.search(np.ones(4), top_k=5, spaces=("object",)) is not None


def test_label_facets(sample_index):
    facets = sample_index.label_facets(10)
    counts = {f["id"]: f["count"] for f in facets}
    assert counts["car"] == 2 and counts["dog"] == 1 and counts["person"] == 1
    assert len(sample_index.label_facets(1)) == 1


def test_helpers_resize_and_crop_pad():
    img = np.zeros((100, 200, 3), dtype=np.uint8)
    small = _resize_max(img, 50)
    assert max(small.shape[:2]) == 50
    crop = _crop_with_pad(img, (20, 20, 60, 60), pad=0.1)
    assert crop.shape[:2] == (48, 48)


# --- indexation --------------------------------------------------------------
def _write_image(path, color=(255, 0, 0)):
    import cv2
    path.parent.mkdir(parents=True, exist_ok=True)
    img = np.zeros((64, 64, 3), dtype=np.uint8)
    img[:] = color
    cv2.imwrite(str(path), img)


def test_indexer_images_incremental_and_modified(tmp_path):
    corpus = tmp_path / "corpus"
    _write_image(corpus / "images" / "a.png", (255, 0, 0))
    idx = Index(tmp_path / "ix")
    indexer = Indexer(idx, FakeEmbedder(), FakeDetector(), sample_fps=1,
                      scene_cuts=False)
    stats = indexer.index_folder(corpus, corpus_root=corpus)
    assert stats == {"images": 1, "videos": 0, "skipped": 0, "errors": 0,
                     "errors_detail": []}
    st = idx.stats()
    assert st["media"] == 1 and st["spaces"] == {"frame": 1, "object": 1}
    assert idx._meta("embedding_model") == "fake-siglip"
    assert idx._meta("corpus_root") == str(corpus.resolve())
    assert all((idx.crops / f).is_file() for f in [f"{i}.jpg" for i in (1, 2)])
    # relance : tout est ignoré (SHA-1 identique)
    stats2 = indexer.index_folder(corpus, corpus_root=corpus)
    assert stats2["skipped"] == 1 and stats2["images"] == 0
    assert idx.stats()["media"] == 1
    # contenu modifié au même chemin : remplacement propre
    _write_image(corpus / "images" / "a.png", (0, 255, 0))
    stats3 = indexer.index_folder(corpus, corpus_root=corpus)
    assert stats3["images"] == 1
    assert idx.stats()["media"] == 1 and idx.stats()["segments"] == 2
    idx.close()


def test_indexer_skips_duplicate_content_and_handles_errors(tmp_path):
    corpus = tmp_path / "corpus"
    _write_image(corpus / "images" / "a.png", (255, 0, 0))
    _write_image(corpus / "images" / "copie.png", (255, 0, 0))
    (corpus / "images" / "lisezmoi.txt").write_text("ignore")
    idx = Index(tmp_path / "ix")
    indexer = Indexer(idx, FakeEmbedder(), FakeDetector(), scene_cuts=False)
    stats = indexer.index_folder(corpus, corpus_root=corpus)
    assert stats["images"] == 1 and stats["skipped"] == 1 and stats["errors"] == 0
    idx.close()


def test_indexer_rolls_back_on_embedding_error(tmp_path):
    corpus = tmp_path / "corpus"
    _write_image(corpus / "images" / "a.png", (255, 0, 0))
    idx = Index(tmp_path / "ix")
    indexer = Indexer(idx, FakeEmbedder(fail=True), FakeDetector(), scene_cuts=False)
    stats = indexer.index_folder(corpus, corpus_root=corpus)
    assert stats["errors"] == 1
    assert idx.stats()["media"] == 0 and idx.stats()["vectors"] == 0
    assert list(idx.crops.glob("*.jpg")) == []
    idx.close()


def test_indexer_rejects_incompatible_model(tmp_path):
    corpus = tmp_path / "corpus"
    _write_image(corpus / "images" / "a.png", (255, 0, 0))
    idx = Index(tmp_path / "ix")
    Indexer(idx, FakeEmbedder(), FakeDetector(), scene_cuts=False).index_folder(
        corpus, corpus_root=corpus)
    other = FakeEmbedder()
    other.model_name = "other-model"
    with pytest.raises(ValueError):
        Indexer(idx, other, FakeDetector(), scene_cuts=False).index_folder(
            corpus, corpus_root=corpus)
    idx.close()


def _make_video(path, n=20, size=(64, 64), fps=10.0):
    import cv2
    import pytest as _pytest
    path.parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"),
                             fps, size)
    if not writer.isOpened():
        _pytest.skip("codec MJPG indisponible")
    for i in range(n):
        frame = np.zeros((size[1], size[0], 3), dtype=np.uint8)
        frame[10:min(50, size[1] - 10), 10:min(50, size[0] - 10)] = (i * 10, 100, 150)
        writer.write(frame)
    writer.release()
    return path


def test_indexer_video_tracking(tmp_path):
    corpus = tmp_path / "corpus"
    _make_video(corpus / "videos" / "clip.avi")
    idx = Index(tmp_path / "ix")
    dets = [{"label": "person", "score": 0.95, "box": (10.0, 10.0, 50.0, 50.0)}]
    indexer = Indexer(idx, FakeEmbedder(), FakeDetector(dets=dets),
                      sample_fps=2.0, scene_cuts=True)
    stats = indexer.index_folder(corpus, corpus_root=corpus)
    assert stats["videos"] == 1
    st = idx.stats()
    assert st["frames"] >= 2
    tracks = idx.db.execute(
        "SELECT kind, label, t_start, t_end, frame_seg_id FROM segments "
        "WHERE kind='object'").fetchall()
    assert tracks, "une piste vidéo doit être émise après >= 2 détections"
    kind, label, t0, t1, parent = tracks[0]
    assert label == "person" and t1 > t0
    assert parent is not None
    idx.close()


def test_indexer_video_opencv_fallback(tmp_path, monkeypatch):
    corpus = tmp_path / "corpus"
    _make_video(corpus / "videos" / "clip.avi", n=20)
    monkeypatch.setenv("FINDME_FFMPEG", "0")
    idx = Index(tmp_path / "ix")
    dets = [{"label": "person", "score": 0.95, "box": (10.0, 10.0, 50.0, 50.0)}]
    indexer = Indexer(idx, FakeEmbedder(), FakeDetector(dets=dets),
                      sample_fps=2.0, scene_cuts=False)
    stats = indexer.index_folder(corpus, corpus_root=corpus)
    assert stats["videos"] == 1
    assert idx.stats()["frames"] >= 2
    idx.close()


def test_indexer_ffmpeg_decoder_if_available(tmp_path):
    from findme.index import _ffmpeg_enabled, _iter_ffmpeg_frames, _use_ffmpeg_cuda
    if not _ffmpeg_enabled():
        pytest.skip("ffmpeg absent")
    path = _make_video(tmp_path / "clip.avi", n=20, fps=10.0)
    frames = list(_iter_ffmpeg_frames(path, step=5, scene_cuts=False,
                                      use_cuda=_use_ffmpeg_cuda(path)))
    assert len(frames) == 4
    assert [round(t, 2) for t, _ in frames] == [0.0, 0.5, 1.0, 1.5]
    assert frames[0][1].shape == (64, 64, 3)


def test_indexer_robustness_20_varied_inputs(tmp_path):
    """20 entrées variées (formats, tailles, sombre, vertical, sans personne)."""
    import cv2
    corpus = tmp_path / "corpus"
    (corpus / "images").mkdir(parents=True)
    formats = [".jpg", ".png", ".bmp", ".webp"]
    shapes = [(64, 64), (100, 40), (40, 100), (80, 120), (32, 32)]
    n = 0
    for i in range(16):
        h, w = shapes[i % len(shapes)]
        if i % 4 == 0:
            img = np.zeros((h, w, 3), dtype=np.uint8)  # sombre / noir
        elif i % 4 == 1:
            img = np.full((h, w, 3), 255, dtype=np.uint8)  # surexposé
        else:
            img = np.random.default_rng(i).integers(
                0, 256, (h, w, 3), dtype=np.uint8)
        p = corpus / "images" / f"varied_{i}{formats[i % len(formats)]}"
        ok = cv2.imwrite(str(p), img)
        if ok:
            n += 1
    assert n == 16
    for i in range(4):
        _make_video(corpus / "videos" / f"silent_{i}.avi", n=8,
                    size=(40 + 8 * i, 40 + 8 * i), fps=10.0)
    idx = Index(tmp_path / "ix")
    # détecteur sans détection = média sans personne
    stats = Indexer(idx, FakeEmbedder(), FakeDetector(dets=[]),
                    sample_fps=2.0, scene_cuts=False).index_folder(
        corpus, corpus_root=corpus)
    assert stats["images"] == 16 and stats["videos"] == 4
    assert stats["errors"] == 0
    assert idx.stats()["media"] == 20
    idx.close()


def test_search_is_deterministic_and_case_accent_insensitive(sample_index):
    q = np.array([1, 0, 0, 0], dtype=np.float32)
    a = sample_index.search(q, top_k=10, fusion="context")
    b = sample_index.search(q, top_k=10, fusion="context")
    assert [(r["seg_id"], r["score"]) for r in a] == [
        (r["seg_id"], r["score"]) for r in b]
    emb = FakeEmbedder()
    vec1 = emb.embed_text(["CHIEN"])[0]
    vec2 = emb.embed_text(["chien"])[0]
    assert np.allclose(vec1, vec2)
    assert sample_index.search(vec1, top_k=5)[0]["score"] > 0


def test_temporal_aggregation_attenuates_isolated_video_frame(tmp_path):
    """Une frame isolée très proche est lissée ; une scène récurrente reste en tête."""
    idx = Index(tmp_path / "ix")
    iso = add_media(idx, "videos/isolated.mp4", kind="video", sha="sha-iso",
                    duration=10.0)
    add_segment(idx, iso, "frame", "scene", [1, 0, 0, 0], t0=0, t1=0, t_best=0)
    add_segment(idx, iso, "frame", "scene", [0, 1, 0, 0], t0=1, t1=1, t_best=1)
    add_segment(idx, iso, "frame", "scene", [0, 1, 0, 0], t0=2, t1=2, t_best=2)
    idx.complete_media(iso)
    sus = add_media(idx, "videos/sustained.mp4", kind="video", sha="sha-sus",
                    duration=40.0)
    for t in (30.0, 31.0, 32.0):
        add_segment(idx, sus, "frame", "scene", [0.7, 0.714, 0, 0],
                    t0=t, t1=t, t_best=t)
    idx.complete_media(sus)
    idx.set_meta("schema_version", "3")
    idx.set_meta("embedding_model", "fake-siglip")
    idx.commit()

    q = np.array([1, 0, 0, 0], dtype=np.float32)
    raw = idx.search(q, top_k=5, spaces=("frame",), fusion="max",
                     temporal_agg="none")
    smooth = idx.search(q, top_k=5, spaces=("frame",), fusion="max",
                        temporal_agg="gauss")
    default = idx.search(q, top_k=5, spaces=("frame",), fusion="max")
    assert raw[0]["media_path"] == "videos/isolated.mp4"
    assert abs(raw[0]["score"] - 1.0) < 1e-5
    assert smooth[0]["media_path"] == "videos/sustained.mp4"
    assert abs(smooth[0]["score"] - 0.7) < 1e-3
    iso_smooth = next(r for r in smooth if r["media_path"] == "videos/isolated.mp4")
    assert iso_smooth["score"] < 0.6  # pic isolé fortement atténué par ses voisins
    assert default[0]["media_path"] == smooth[0]["media_path"]
    with pytest.raises(ValueError):
        idx.search(q, temporal_agg="moyenne")
    idx.close()
