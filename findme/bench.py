"""Harnais d'évaluation Find-me : métriques, dédoublonnage, latence.

Le protocole est documenté dans ``docs/DECISIONS.md`` (D-004) et
``TECHNICAL.md``. Toutes les métriques sont calculées sur les résultats
renvoyés par :meth:`findme.index.Index.search` sans aucune règle spéciale par
requête.
"""
from __future__ import annotations

import json
import statistics
import time
from pathlib import Path

import numpy as np

from .confidence import assess_confidence
from .config import (DEDUP_GAP, DEFAULT_MAX_PER_MEDIA, DEFAULT_TOP,
                     TEMPORAL_AGG, TEMPORAL_WINDOW)
from .index import VALID_SPACES


# ---------------------------------------------------------------------------
# Chargement / validation du jeu de requêtes
# ---------------------------------------------------------------------------
def load_queries(path: Path | str) -> list[dict]:
    data = json.loads(Path(path).read_text())
    queries = data["queries"] if isinstance(data, dict) else data
    return queries


def validate_queries(queries: list[dict], strict: bool = True) -> list[str]:
    """Vérifie ids, splits, doublons de requêtes et cibles bien formées."""
    problems: list[str] = []
    seen_ids = set()
    seen_text: dict[str, str] = {}
    allowed = {"dev", "test"}
    for q in queries:
        qid = q.get("id")
        if qid in seen_ids:
            problems.append(f"id dupliqué: {qid}")
        seen_ids.add(qid)
        split = q.get("split")
        if split not in allowed:
            problems.append(f"id {qid}: split invalide {split!r}")
        text = (q.get("query") or "").strip().lower()
        if not text:
            problems.append(f"id {qid}: requête vide")
        if text in seen_text:
            problems.append(
                f"requête dupliquée: {q.get('query')!r} (ids {seen_text[text]} et {qid})")
        seen_text[text] = qid
        targets = q.get("targets")
        negative = bool(q.get("negative"))
        if not isinstance(targets, list):
            problems.append(f"id {qid}: cibles invalides")
            continue
        if not targets and not negative:
            problems.append(f"id {qid}: aucune cible")
            continue
        if negative and targets:
            problems.append(f"id {qid}: requête négative avec cibles")
            continue
        for t in targets:
            if not t.get("media"):
                problems.append(f"id {qid}: cible sans média")
            t0, t1 = t.get("t0"), t.get("t1")
            if (t0 is None) != (t1 is None):
                problems.append(f"id {qid}: t0/t1 incohérents pour {t.get('media')}")
            if t0 is not None and t1 is not None:
                if t0 < 0 or t1 < t0:
                    problems.append(f"id {qid}: intervalle invalide {t0}-{t1}")
    by_split = {s: sum(1 for q in queries if q.get("split") == s) for s in allowed}
    for s, n in by_split.items():
        if n == 0:
            problems.append(f"split {s} vide")
    if strict and problems:
        raise ValueError("Jeu de requêtes invalide:\n- " + "\n- ".join(problems))
    return problems


# ---------------------------------------------------------------------------
# Correspondance résultat / cible et dédoublonnage
# ---------------------------------------------------------------------------
def result_interval(r: dict) -> tuple[float, float] | None:
    if r.get("t_start") is None and r.get("t_end") is None:
        return None
    a = r.get("t_start")
    b = r.get("t_end")
    if a is None:
        a = b
    if b is None:
        b = a
    return (float(min(a, b)), float(max(a, b)))


def result_time(r: dict) -> float | None:
    """Instant représentatif d'un segment (t_best sinon milieu de l'intervalle)."""
    if r.get("t_best") is not None:
        return float(r["t_best"])
    iv = result_interval(r)
    if iv is None:
        return None
    return (iv[0] + iv[1]) / 2.0


def interval_overlap(a: tuple[float, float], b: tuple[float, float],
                     tol: float = 0.0) -> bool:
    return a[0] <= b[1] + tol and b[0] <= a[1] + tol


def match_target(result: dict, target: dict, tolerance: float = 2.0) -> bool:
    """Un résultat correspond à une cible (média + intervalle ± tolérance)."""
    if result.get("media_path") != target.get("media"):
        return False
    if target.get("t0") is None or target.get("t1") is None:
        # cible image : n'importe quel segment du média
        return result.get("media_kind") == "image" or result_interval(result) is None
    iv = result_interval(result)
    if iv is None:
        return False
    return interval_overlap(iv, (float(target["t0"]), float(target["t1"])), tolerance)


def temporal_error(result: dict, target: dict) -> float | None:
    """Écart (s) entre l'instant représentatif et l'intervalle cible (0 si dedans)."""
    if target.get("t0") is None or target.get("t1") is None:
        return None
    t = result_time(result)
    if t is None:
        return None
    t0, t1 = float(target["t0"]), float(target["t1"])
    if t0 <= t <= t1:
        return 0.0
    return min(abs(t - t0), abs(t - t1))


def is_duplicate(r: dict, previous: list[dict], gap: float = DEDUP_GAP) -> bool:
    """Vrai si ``r`` répète un résultat précédent (même média / intervalle proche)."""
    for other in previous:
        if other.get("media_id") != r.get("media_id"):
            continue
        if r.get("media_kind") == "image":
            return True
        iv_r, iv_o = result_interval(r), result_interval(other)
        if iv_r is None or iv_o is None:
            return True
        if iv_r[0] - gap <= iv_o[1] and iv_o[0] - gap <= iv_r[1]:
            return True
    return False


# ---------------------------------------------------------------------------
# Métriques d'une requête et agrégation
# ---------------------------------------------------------------------------
def evaluate_query(results: list[dict], query: dict, top_k: int = 10,
                   tolerance: float = 2.0) -> dict:
    results = results[:top_k]
    targets = query.get("targets", [])
    if query.get("negative"):
        # Requête négative : aucune cible dans le corpus. On mesure le taux de
        # faux positifs (@k) et le score maximal renvoyé (marge de calibration).
        scores = [float(r.get("score", 0.0)) for r in results]
        return {
            "hit@1": False, "hit@5": False, "hit@10": False,
            "recall_targets@10": 0.0, "ap": 0.0,
            "duplicates": (sum(is_duplicate(r, results[:i])
                               for i, r in enumerate(results)) / len(results))
            if results else 0.0,
            "n_results": len(results), "first_hit_rank": None,
            "temporal_errors": [],
            "negative": True,
            "false_positive@1": bool(results[:1]),
            "false_positive@5": bool(results[:5]),
            "false_positive@10": bool(results[:10]),
            "top_score": max(scores) if scores else None,
        }
    per_rank_hit: list[bool] = []
    matched: set[int] = set()
    precisions: list[float] = []
    matched_temporal_errors: list[float] = []

    for rank, r in enumerate(results, 1):
        hit_targets = [ti for ti, t in enumerate(targets) if match_target(r, t, tolerance)]
        per_rank_hit.append(bool(hit_targets))
        new = [ti for ti in hit_targets if ti not in matched]
        if new:
            matched.add(new[0])
            precisions.append(len(matched) / rank)
            # erreur temporelle sur la cible temporelle correspondante
            for ti in new:
                err = temporal_error(r, targets[ti])
                if err is not None:
                    matched_temporal_errors.append(err)
                    break

    denom = min(len(targets), top_k)
    ap = sum(precisions) / denom if denom else 0.0
    dups = [is_duplicate(r, results[:i]) for i, r in enumerate(results)]
    return {
        "hit@1": any(per_rank_hit[:1]),
        "hit@5": any(per_rank_hit[:5]),
        "hit@10": any(per_rank_hit[:10]),
        "recall_targets@10": (len(matched) / len(targets)) if targets else 0.0,
        "ap": ap,
        "duplicates": (sum(dups) / len(results)) if results else 0.0,
        "n_results": len(results),
        "first_hit_rank": next((i + 1 for i, h in enumerate(per_rank_hit) if h), None),
        "temporal_errors": matched_temporal_errors,
    }


def _percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    vals = sorted(values)
    k = (len(vals) - 1) * p
    lo, hi = int(np.floor(k)), int(np.ceil(k))
    if lo == hi:
        return float(vals[lo])
    return float(vals[lo] + (vals[hi] - vals[lo]) * (k - lo))


def _bootstrap_ci(values: list[float], n_boot: int = 2000,
                  seed: int = 42) -> list[float] | None:
    """IC 95 % percentile par bootstrap sur les requêtes positives."""
    if not values:
        return None
    arr = np.asarray(values, dtype=np.float64)
    if len(arr) == 1:
        return [float(arr[0]), float(arr[0])]
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(arr), size=(n_boot, len(arr)))
    means = arr[idx].mean(axis=1)
    return [float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))]


def _mean_metrics(subset: list[dict]) -> dict:
    n = len(subset)
    if not n:
        return {"n": 0}
    return {
        "n": n,
        "R@1": sum(q["hit@1"] for q in subset) / n,
        "R@5": sum(q["hit@5"] for q in subset) / n,
        "R@10": sum(q["hit@10"] for q in subset) / n,
        "mAP@10": sum(q["ap"] for q in subset) / n,
        "duplicates@10": sum(q["duplicates"] for q in subset) / n,
    }


def aggregate(per_query: list[dict], n_boot: int = 2000) -> dict:
    """Agrège les métriques ; les requêtes négatives sont traitées à part."""
    positives = [q for q in per_query if not q.get("negative")]
    negatives = [q for q in per_query if q.get("negative")]
    n = len(positives)
    if not n:
        return {}
    temporal = [e for q in positives for e in q["temporal_errors"]]
    lat_search = [q["search_ms"] for q in per_query]
    lat_embed = [q["embed_ms"] for q in per_query]
    lat_total = [q["total_ms"] for q in per_query]
    main = _mean_metrics(positives)
    out = {
        "queries": n,
        "queries_total": len(per_query),
        "R@1": main["R@1"],
        "R@5": main["R@5"],
        "R@10": main["R@10"],
        "mAP@10": main["mAP@10"],
        "duplicates@10": main["duplicates@10"],
        "temporal_error_median_s": (statistics.median(temporal) if temporal else None),
        "temporal_errors_n": len(temporal),
        "latency_embed_ms_median": statistics.median(lat_embed),
        "latency_search_ms_median": statistics.median(lat_search),
        "latency_search_ms_p95": _percentile(lat_search, 0.95),
        "latency_total_ms_median": statistics.median(lat_total),
        "latency_total_ms_p95": _percentile(lat_total, 0.95),
        "ci95": {
            "R@1": _bootstrap_ci([float(q["hit@1"]) for q in positives], n_boot),
            "R@5": _bootstrap_ci([float(q["hit@5"]) for q in positives], n_boot),
            "R@10": _bootstrap_ci([float(q["hit@10"]) for q in positives], n_boot),
            "mAP@10": _bootstrap_ci([q["ap"] for q in positives], n_boot),
        },
    }
    # Par catégorie de requête (champ optionnel "category").
    cats: dict[str, list[dict]] = {}
    for q in positives:
        cats.setdefault(str(q.get("category") or "non classé"), []).append(q)
    out["by_category"] = {k: _mean_metrics(v) for k, v in sorted(cats.items())}
    # Rappel des cibles vidéo et requêtes sans cible retrouvée.
    video_q = [q for q in positives if q.get("n_video_targets", 0) > 0
               or q.get("video_target_recall") is not None]
    if video_q:
        vals = [q.get("video_target_recall", 0.0) for q in video_q]
        out["video_target_recall@10_mean"] = sum(vals) / len(vals)
    out["queries_without_hit@10"] = sum(1 for q in positives if not q["hit@10"])
    out["low_confidence_rate"] = (
        sum(1 for q in positives if q.get("confidence") == "low") / n)
    if negatives:
        k = len(negatives)
        out["negatives"] = {
            "n": k,
            "false_positive@1": sum(q["false_positive@1"] for q in negatives) / k,
            "false_positive@5": sum(q["false_positive@5"] for q in negatives) / k,
            "false_positive@10": sum(q["false_positive@10"] for q in negatives) / k,
            "low_confidence_rate": (
                sum(1 for q in negatives
                    if q.get("confidence") == "low") / k),
            "top_score_median": statistics.median(
                q["top_score"] for q in negatives if q.get("top_score") is not None)
            if any(q.get("top_score") is not None for q in negatives) else None,
        }
    return out


# ---------------------------------------------------------------------------
# Exécution
# ---------------------------------------------------------------------------
def resolve_spaces(spaces: str | None) -> tuple[str, ...] | None:
    if not spaces or spaces == "both":
        return None
    if spaces == "object":
        return ("object",)
    if spaces == "frame":
        return ("frame",)
    raise ValueError(f"espaces invalides: {spaces!r}")


def parse_weights(spec: str | None) -> dict | None:
    if not spec:
        return None
    out: dict[str, float] = {}
    for part in spec.split(","):
        if not part.strip():
            continue
        if "=" not in part:
            raise ValueError(f"poids invalide: {part!r}")
        k, v = part.split("=", 1)
        out[k.strip()] = float(v)
    return out


def run_bench(index, embedder, queries: list[dict], *, split: str = "all",
              top_k: int = 10, spaces: str | None = None,
              fusion: str = "context", weights: dict | None = None,
              dedup: bool = True, tolerance: float = 2.0,
              max_per_media: int | None = DEFAULT_MAX_PER_MEDIA,
              progress=None, verify_targets: bool = True,
              expansion: bool = False,
              expansion_weight: float | None = None,
              temporal_agg: str | None = None,
              temporal_window: float | None = None) -> dict:
    from .query import embed_query

    validate_queries(queries)
    subset = [q for q in queries if split == "all" or q.get("split") == split]
    if not subset:
        raise ValueError(f"aucune requête pour le split {split!r}")
    if verify_targets:
        existing = {row[0] for row in index.db.execute("SELECT path FROM media")}
        missing = sorted({t["media"] for q in subset for t in q["targets"]}
                         - existing)
        if missing:
            raise ValueError("Cibles absentes de l'index: " + ", ".join(missing[:5]))

    sp = resolve_spaces(spaces)
    # Embeddings texte mesurés séparément ; un batching unique fausse la latence
    # unitaire, on encode donc requête par requête pour mesurer la latence réelle.
    per_query: list[dict] = []
    details: list[dict] = []
    for i, q in enumerate(subset):
        t0 = time.perf_counter()
        vec, expansions = embed_query(
            embedder, q["query"], expansion=expansion,
            expansion_weight=expansion_weight)
        t_embed = (time.perf_counter() - t0) * 1000.0
        t1 = time.perf_counter()
        results = index.search(vec, top_k=top_k, spaces=sp, fusion=fusion,
                               weights=weights, dedup=dedup,
                               max_per_media=max_per_media,
                               temporal_agg=temporal_agg,
                               temporal_window=temporal_window)
        t_search = (time.perf_counter() - t1) * 1000.0
        metrics = evaluate_query(results, q, top_k=top_k, tolerance=tolerance)
        temporal_errors = metrics.pop("temporal_errors")
        # rappel des cibles vidéo parmi les cibles temporelles
        video_targets = [t for t in q.get("targets", [])
                         if t.get("t0") is not None and t.get("t1") is not None]
        video_recall = None
        if video_targets:
            matched_v = set()
            for rank, r in enumerate(results[:top_k]):
                for ti, t in enumerate(video_targets):
                    if ti in matched_v:
                        continue
                    if match_target(r, t, tolerance):
                        matched_v.add(ti)
            video_recall = len(matched_v) / len(video_targets)
        confidence = assess_confidence(results)
        metrics.update({
            "id": q.get("id"), "split": q.get("split"), "query": q["query"],
            "category": q.get("category"), "negative": bool(q.get("negative")),
            "expansions": expansions,
            "confidence": confidence["level"],
            "n_video_targets": len(video_targets),
            "video_target_recall": video_recall,
            "embed_ms": t_embed, "search_ms": t_search,
            "total_ms": t_embed + t_search,
            "first_hit_rank": metrics["first_hit_rank"],
            "top": [
                {"rank": rank, "score": round(r["score"], 4),
                 "media": r["media_path"], "space": r.get("space"),
                 "kind": r.get("kind"), "t_start": r.get("t_start"),
                 "t_end": r.get("t_end"), "t_best": r.get("t_best"),
                 "label": r.get("label")}
                for rank, r in enumerate(results[:5], 1)
            ],
        })
        # retire la liste lourde des erreurs brutes avant sérialisation
        metrics["temporal_errors"] = temporal_errors
        per_query.append(metrics)
        if progress:
            progress(i + 1, len(subset), q["query"])

    summary = aggregate(per_query)
    for m in per_query:
        m.pop("temporal_errors", None)
    config = {
        "split": split, "top_k": top_k, "spaces": spaces or "both",
        "fusion": fusion, "weights": weights, "dedup": dedup,
        "max_per_media": max_per_media,
        "tolerance_s": tolerance, "expansion": expansion,
        "expansion_weight": expansion_weight if expansion else None,
        "temporal_agg": TEMPORAL_AGG if temporal_agg is None else temporal_agg,
        "temporal_window": (TEMPORAL_WINDOW if temporal_window is None
                            else temporal_window),
    }
    return {"config": config, "summary": summary, "queries": per_query}


def format_summary(report: dict) -> str:
    s = report["summary"]
    c = report["config"]
    lines = [
        f"split={c['split']} espaces={c['spaces']} fusion={c['fusion']} "
        f"poids={c['weights']} dedup={c['dedup']} "
        f"temporel={c.get('temporal_agg', 'none')} n={s['queries']}",
        f"  R@1={s['R@1']*100:.1f}%  R@5={s['R@5']*100:.1f}%  "
        f"R@10={s['R@10']*100:.1f}%  mAP@10={s['mAP@10']*100:.1f}%",
        f"  doublons@10={s['duplicates@10']*100:.1f}%  "
        f"erreur temp. médiane={s['temporal_error_median_s']}s "
        f"(n={s['temporal_errors_n']})",
        f"  latence médiane: embed={s['latency_embed_ms_median']:.1f}ms "
        f"search={s['latency_search_ms_median']:.1f}ms "
        f"total={s['latency_total_ms_median']:.1f}ms "
        f"(p95 {s['latency_total_ms_p95']:.1f}ms)",
    ]
    ci = s.get("ci95") or {}
    if ci.get("R@1") and ci.get("mAP@10"):
        lines.append(
            f"  IC95%: R@1=[{ci['R@1'][0]*100:.1f}–{ci['R@1'][1]*100:.1f}] "
            f"R@5=[{ci['R@5'][0]*100:.1f}–{ci['R@5'][1]*100:.1f}] "
            f"mAP@10=[{ci['mAP@10'][0]:.3f}–{ci['mAP@10'][1]:.3f}]")
    cats = s.get("by_category") or {}
    if len(cats) > 1:
        parts = [f"{name}(n={m['n']}): R@5={m['R@5']*100:.0f}% mAP={m['mAP@10']:.2f}"
                 for name, m in cats.items()]
        lines.append("  catégories: " + " | ".join(parts))
    neg = s.get("negatives")
    if neg:
        lines.append(
            f"  négatives n={neg['n']}: FP@1={neg['false_positive@1']*100:.0f}% "
            f"FP@5={neg['false_positive@5']*100:.0f}% "
            f"FP@10={neg['false_positive@10']*100:.0f}% "
            f"signalées basses={neg.get('low_confidence_rate', 0.0)*100:.0f}% "
            f"score max médian={neg['top_score_median']:.3f}"
            if neg.get("top_score_median") is not None else
            f"  négatives n={neg['n']}: FP@10={neg['false_positive@10']*100:.0f}%")
    return "\n".join(lines)


def write_report(report: dict, path: Path | str) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")


__all__ = [
    "load_queries", "validate_queries", "match_target", "temporal_error",
    "is_duplicate", "evaluate_query", "aggregate", "run_bench",
    "format_summary", "write_report", "parse_weights", "resolve_spaces",
    "VALID_SPACES",
]
