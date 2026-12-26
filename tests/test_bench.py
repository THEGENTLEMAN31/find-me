"""Tests du harnais d'évaluation (métriques, correspondance, dédoublonnage)."""
import json

import numpy as np
import pytest

from findme.bench import (aggregate, evaluate_query, format_summary,
                          interval_overlap, is_duplicate, load_queries,
                          match_target, parse_weights, resolve_spaces,
                          run_bench, temporal_error, validate_queries,
                          write_report)
from findme.index import Index
from findme.confidence import assess_confidence
from tests.conftest import FakeEmbedder, add_media, add_segment


def _r(media="videos/v.mp4", kind="video", t0=5.0, t1=8.0, t_best=6.0, mid=1, seg=1):
    return {"media_path": media, "media_kind": kind, "t_start": t0, "t_end": t1,
            "t_best": t_best, "media_id": mid, "seg_id": seg}


def test_validate_queries_detects_problems():
    good = [
        {"id": 1, "split": "dev", "query": "un chien",
         "targets": [{"media": "images/a.jpg", "t0": None, "t1": None}]},
        {"id": 2, "split": "test", "query": "une voiture",
         "targets": [{"media": "videos/v.mp4", "t0": 1, "t1": 3}]},
    ]
    assert validate_queries(good) == []
    bad = [
        {"id": 1, "split": "dev", "query": "x", "targets": []},
        {"id": 1, "split": "autre", "query": "x",
         "targets": [{"media": "a", "t0": 1, "t1": None}]},
        {"id": 3, "split": "dev", "query": "X",
         "targets": [{"media": "a", "t0": 5, "t1": 2}]},
        {"id": 4, "split": "test", "query": "x", "targets": [{"media": "a"}]},
    ]
    problems = validate_queries(bad, strict=False)
    text = "\n".join(problems)
    assert "id dupliqué" in text
    assert "split invalide" in text
    assert "requête dupliquée" in text
    assert "t0/t1 incohérents" in text
    assert "intervalle invalide" in text
    assert "aucune cible" in text
    with pytest.raises(ValueError):
        validate_queries(bad)


def test_load_and_real_queries_are_valid():
    queries = load_queries("benchmark/queries.json")
    assert len(queries) == 40
    assert sum(q["split"] == "dev" for q in queries) == 20
    assert sum(q["split"] == "test" for q in queries) == 20
    assert validate_queries(queries) == []


def test_benchmark_v2_is_sealed_and_valid():
    import hashlib
    from pathlib import Path
    root = Path("benchmark/v2")
    sealed = json.loads((root / "SEALED.json").read_text())
    assert hashlib.sha256((root / "queries.json").read_bytes()).hexdigest() == \
        sealed["queries_sha256"]
    assert hashlib.sha256((root / "corpus_manifest.json").read_bytes()).hexdigest() == \
        sealed["corpus_manifest_sha256"]
    queries = load_queries(root / "queries.json")
    assert len(queries) == 108
    positives = [q for q in queries if not q.get("negative")]
    negatives = [q for q in queries if q.get("negative")]
    assert len(positives) == 100 and len(negatives) == 8
    assert sum(q["split"] == "dev" for q in positives) == 50
    assert sum(q["split"] == "test" for q in positives) == 50
    assert validate_queries(queries) == []
    categories = {q["category"] for q in positives}
    assert categories == {"objet_attribut", "scene", "action", "relation", "complexe"}
    manifest = {e["file"] for e in json.loads(
        (root / "corpus_manifest.json").read_text())}
    assert len(manifest) == 581
    video_targets = 0
    for q in positives:
        for t in q.get("targets", []):
            assert t["media"] in manifest
            if t["t0"] is not None:
                assert t["t1"] >= t["t0"]
                video_targets += 1
    assert video_targets == 32
    assert sum(len(q.get("targets", [])) for q in positives) == 214


def test_match_target_image_and_video_tolerance():
    img_target = {"media": "images/a.jpg", "t0": None, "t1": None}
    assert match_target(_r("images/a.jpg", "image", None, None, None), img_target)
    assert not match_target(_r("images/b.jpg", "image", None, None, None), img_target)
    vid_target = {"media": "videos/v.mp4", "t0": 10, "t1": 14}
    assert match_target(_r(t0=8, t1=9), vid_target, tolerance=2.0)  # 9+2 >= 10
    assert not match_target(_r(t0=7.5, t1=7.9), vid_target, tolerance=2.0)
    assert match_target(_r(t0=15, t1=16), vid_target, tolerance=2.0)
    assert not match_target({"media": "videos/v.mp4", "media_kind": "video",
                             "t_start": None, "t_end": 5}, vid_target)
    assert interval_overlap((0, 1), (1, 2))
    assert not interval_overlap((0, 1), (1.1, 2))


def test_temporal_error():
    target = {"media": "v", "t0": 10, "t1": 14}
    assert temporal_error(_r(t_best=12), target) == 0.0
    assert temporal_error(_r(t_best=8), target) == 2.0
    assert temporal_error(_r(t_best=16), target) == 2.0
    assert temporal_error(_r(t_best=None, t0=15, t1=15), target) == 1.0
    assert temporal_error(_r(t_best=10), {"media": "v", "t0": None, "t1": None}) is None


def test_is_duplicate_images_and_video_gap():
    a = _r("images/a.jpg", "image", None, None, None, mid=1, seg=1)
    b = _r("images/a.jpg", "image", None, None, None, mid=1, seg=2)
    c = _r("images/b.jpg", "image", None, None, None, mid=2, seg=3)
    assert is_duplicate(b, [a])
    assert not is_duplicate(c, [a])
    v1 = _r(t0=1, t1=3, mid=3, seg=4)
    v2 = _r(t0=4.5, t1=5, mid=3, seg=5)
    v3 = _r(t0=8, t1=9, mid=3, seg=6)
    assert is_duplicate(v2, [v1])  # écart 1.5 s <= 2 s
    assert not is_duplicate(v3, [v1, v2])


def test_evaluate_query_perfect_and_multitarget():
    q = {"query": "chiens", "targets": [
        {"media": "images/a.jpg", "t0": None, "t1": None},
        {"media": "images/b.jpg", "t0": None, "t1": None},
    ]}
    results = [
        _r("images/a.jpg", "image", None, None, None, mid=1, seg=1),
        _r("images/b.jpg", "image", None, None, None, mid=2, seg=2),
        _r("images/c.jpg", "image", None, None, None, mid=3, seg=3),
    ]
    m = evaluate_query(results, q, top_k=10)
    assert m["hit@1"] and m["hit@5"] and m["hit@10"]
    assert m["recall_targets@10"] == 1.0
    assert abs(m["ap"] - (1.0 + 1.0) / 2) < 1e-9
    assert m["first_hit_rank"] == 1
    # un seul résultat cible sur 2 -> AP = 1/2
    m2 = evaluate_query(results[:1], q, top_k=10)
    assert m2["recall_targets@10"] == 0.5
    assert abs(m2["ap"] - 0.5) < 1e-9


def test_evaluate_query_duplicates_and_temporal_error():
    q = {"query": "voiture", "targets": [
        {"media": "videos/v.mp4", "t0": 5, "t1": 8},
    ]}
    results = [
        _r(t0=5, t1=8, t_best=6, mid=1, seg=1),
        _r(t0=6, t1=9, t_best=7, mid=1, seg=2),  # doublon du premier
        _r("images/z.jpg", "image", None, None, None, mid=2, seg=3),
    ]
    m = evaluate_query(results, q, top_k=10)
    assert m["ap"] == 1.0
    assert abs(m["duplicates"] - 1 / 3) < 1e-9
    assert m["temporal_errors"] == [0.0]


def test_evaluate_query_empty_results():
    q = {"query": "x", "targets": [{"media": "a.jpg", "t0": None, "t1": None}]}
    m = evaluate_query([], q)
    assert m["hit@1"] is False and m["ap"] == 0.0 and m["duplicates"] == 0.0
    assert m["first_hit_rank"] is None


def test_aggregate_metrics():
    per_q = [
        {"hit@1": True, "hit@5": True, "hit@10": True, "ap": 1.0,
         "duplicates": 0.0, "temporal_errors": [0.0, 2.0],
         "embed_ms": 10.0, "search_ms": 5.0, "total_ms": 15.0},
        {"hit@1": False, "hit@5": False, "hit@10": True, "ap": 0.5,
         "duplicates": 0.5, "temporal_errors": [],
         "embed_ms": 20.0, "search_ms": 15.0, "total_ms": 35.0},
    ]
    s = aggregate(per_q)
    assert s["queries"] == 2
    assert s["R@1"] == 0.5 and s["R@5"] == 0.5 and s["R@10"] == 1.0
    assert s["mAP@10"] == 0.75 and s["duplicates@10"] == 0.25
    assert s["temporal_error_median_s"] == 1.0
    assert s["temporal_errors_n"] == 2
    assert s["latency_total_ms_median"] == 25.0
    assert aggregate([]) == {}


def test_assess_confidence_levels():
    assert assess_confidence([]) == {
        "level": "none", "top_score": None, "threshold": 0.125}
    low = assess_confidence([{"score": 0.08}, {"score": 0.11}], threshold=0.125)
    assert low == {"level": "low", "top_score": 0.11, "threshold": 0.125}
    ok = assess_confidence([{"score": 0.16}, {"score": 0.12}])
    assert ok["level"] == "normal" and ok["top_score"] == 0.16
    # le tri demandé (ex. par nom) ne doit pas fausser le meilleur score
    rev = assess_confidence([{"score": 0.21}, {"score": 0.13}])
    assert rev["top_score"] == 0.21 and rev["level"] == "normal"


def test_assess_confidence_rounds_before_threshold():
    # 0,1249 s'affiche 0,125 à trois décimales : pas de bannière sous un repère égal.
    border = assess_confidence([{"score": 0.1249}])
    assert border == {"level": "normal", "top_score": 0.125, "threshold": 0.125}
    below = assess_confidence([{"score": 0.1244}])
    assert below == {"level": "low", "top_score": 0.124, "threshold": 0.125}


def test_parse_weights_and_spaces():
    assert parse_weights(None) is None
    assert parse_weights("object=0.6, context=0.4,frame=1") == {
        "object": 0.6, "context": 0.4, "frame": 1.0}
    with pytest.raises(ValueError):
        parse_weights("object")
    assert resolve_spaces("object") == ("object",)
    assert resolve_spaces("frame") == ("frame",)
    assert resolve_spaces("both") is None
    with pytest.raises(ValueError):
        resolve_spaces("nope")


def test_run_bench_end_to_end(tmp_path):
    idx = Index(tmp_path / "ix")
    a = add_media(idx, "images/a.jpg")
    af = add_segment(idx, a, "frame", "scene", [1, 0, 0, 0])
    add_segment(idx, a, "object", "dog", [1, 0, 0, 0], frame_seg_id=af)
    idx.complete_media(a)
    b = add_media(idx, "images/b.jpg")
    add_segment(idx, b, "frame", "scene", [0, 1, 0, 0])
    idx.complete_media(b)
    idx.commit()
    queries = [
        {"id": 1, "split": "dev", "query": "un chien",
         "targets": [{"media": "images/a.jpg", "t0": None, "t1": None}]},
        {"id": 2, "split": "test", "query": "une voiture",
         "targets": [{"media": "images/b.jpg", "t0": None, "t1": None}]},
    ]
    rep = run_bench(idx, FakeEmbedder(), queries, split="dev", top_k=5)
    assert rep["config"]["split"] == "dev"
    assert rep["config"]["temporal_agg"] == "gauss"
    assert rep["queries"][0]["confidence"] in ("normal", "low")
    assert "low_confidence_rate" in rep["summary"]
    assert rep["summary"]["queries"] == 1
    assert rep["summary"]["R@1"] == 1.0
    assert rep["summary"]["mAP@10"] == 1.0
    assert rep["queries"][0]["top"][0]["media"] == "images/a.jpg"
    assert "latency_embed_ms_median" in rep["summary"]
    summary = format_summary(rep)
    assert "R@1=100.0%" in summary
    out = tmp_path / "report.json"
    write_report(rep, out)
    data = json.loads(out.read_text())
    assert data["summary"]["queries"] == 1
    # cible absente de l'index -> erreur explicite
    bad = [{"id": 9, "split": "dev", "query": "x",
            "targets": [{"media": "images/absente.jpg", "t0": None, "t1": None}]}]
    rep_none = run_bench(idx, FakeEmbedder(), queries, split="dev", top_k=5,
                         temporal_agg="none")
    assert rep_none["config"]["temporal_agg"] == "none"
    with pytest.raises(ValueError):
        run_bench(idx, FakeEmbedder(), bad, split="dev")
    with pytest.raises(ValueError):
        run_bench(idx, FakeEmbedder(), queries, split="test", spaces="bogus")
    idx.close()
