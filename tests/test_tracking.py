"""Tests du suivi IoU (segments vidéo)."""
import numpy as np

from findme.tracking import IoUTracker, iou


def _frame():
    return np.zeros((100, 100, 3), dtype=np.uint8)


def _det(box, label="person", score=0.9):
    return {"label": label, "score": score, "box": box}


def test_iou_identical_disjoint_partial():
    assert iou((0, 0, 10, 10), (0, 0, 10, 10)) == 1.0
    assert iou((0, 0, 10, 10), (20, 20, 30, 30)) == 0.0
    assert iou((0, 0, 10, 10), (0, 0, 5, 10)) == 0.5
    # boîte vide
    assert iou((5, 5, 5, 5), (5, 5, 5, 5)) == 0.0


def test_tracker_associates_same_label():
    tr = IoUTracker()
    assert tr.update([_det((10, 10, 50, 50))], _frame(), 0.0) == []
    done = tr.update([_det((12, 10, 52, 50))], _frame(), 1.0)
    assert done == []
    tracks = tr.flush()
    assert len(tracks) == 1
    t = tracks[0]
    assert t.label == "person"
    assert t.hits == 2
    assert (t.t_start, t.t_end) == (0.0, 1.0)


def test_tracker_never_associates_different_labels():
    tr = IoUTracker()
    tr.update([_det((10, 10, 50, 50), label="person")], _frame(), 0.0)
    tr.update([_det((10, 10, 50, 50), label="dog")], _frame(), 1.0)
    tracks = tr.flush()
    assert sorted(t.label for t in tracks) == ["dog", "person"]
    assert all(t.hits == 1 for t in tracks)


def test_tracker_closes_track_after_temporal_gap():
    tr = IoUTracker(max_gap=2.5)
    tr.update([_det((10, 10, 50, 50))], _frame(), 0.0)
    # 1 s : toujours suivi
    assert tr.update([_det((10, 10, 50, 50))], _frame(), 1.0) == []
    # 4 s : trou de 3 s > 2.5 s → l'ancienne piste est clôturée
    done = tr.update([_det((10, 10, 50, 50))], _frame(), 4.0)
    assert len(done) == 1 and done[0].t_end == 1.0
    rest = tr.flush()
    assert len(rest) == 1 and rest[0].t_start == 4.0


def test_tracker_cut_closes_all_tracks():
    tr = IoUTracker()
    tr.update([_det((10, 10, 40, 40)), _det((50, 50, 90, 90), label="car")], _frame(), 0.0)
    done = tr.cut(1.0)
    assert {t.label for t in done} == {"person", "car"}
    assert tr.flush() == []


def test_tracker_splits_track_after_max_seconds():
    tr = IoUTracker(max_seconds=2.0)
    tr.update([_det((10, 10, 50, 50))], _frame(), 0.0)
    done = tr.update([_det((10, 10, 50, 50))], _frame(), 2.0)
    assert len(done) == 1 and done[0].t_end == 0.0
    # la détection courante démarre un nouveau segment
    tracks = tr.flush()
    assert len(tracks) == 1 and tracks[0].t_start == 2.0


def test_tracker_keeps_best_crop_by_quality():
    tr = IoUTracker()
    frame = _frame()
    frame[:] = 10
    tr.update([_det((10, 10, 40, 40), score=0.5)], frame, 0.0)
    big = frame.copy()
    big[:] = 200
    tr.update([_det((10, 10, 60, 60), score=0.9)], big, 1.0)
    t = tr.flush()[0]
    assert t.best_t == 1.0
    assert t.best_score == 0.9
    assert t.best_crop is not None and int(t.best_crop.mean()) == 200
    assert t.best_box == (10, 10, 60, 60)


def test_tracker_global_greedy_assignment():
    """La paire au meilleur IoU est appariée en premier (pas d'ordre naïf)."""
    tr = IoUTracker()
    tr.update([_det((0, 0, 10, 10)), _det((2, 0, 12, 10))], _frame(), 0.0)
    # une seule détection qui recouvre mieux la 2e piste
    tr.update([_det((2, 0, 12, 10))], _frame(), 1.0)
    tracks = tr.flush()
    by_start_box = {t.box if t.hits > 1 else None: t for t in tracks}
    assert any(t.hits == 2 and t.box == (2, 0, 12, 10) for t in tracks)
    assert any(t.hits == 1 for t in tracks)


def test_tracker_ignores_detection_below_iou_threshold():
    tr = IoUTracker(iou_thr=0.3)
    tr.update([_det((0, 0, 10, 10))], _frame(), 0.0)
    tr.update([_det((9, 0, 19, 10))], _frame(), 1.0)
    tracks = tr.flush()
    assert len(tracks) == 2
    assert all(t.hits == 1 for t in tracks)
