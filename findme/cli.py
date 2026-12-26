"""Interface en ligne de commande de Find-me."""
import argparse
import json
import sys
from pathlib import Path

from .config import (CORPUS_DIR, DEFAULT_MAX_PER_MEDIA, DEFAULT_TOP, INDEX_DIR,
                     SAMPLE_FPS, TEMPORAL_WINDOW, __version__)
from .index import Index, Indexer


def _device(name: str) -> str:
    if name != "auto":
        return name
    try:
        import torch
        return "cuda" if torch.cuda.is_available() else "cpu"
    except ImportError:
        return "cpu"


def cmd_index(args) -> int:
    from .detect import Detector
    from .embed import Embedder

    index = Index(args.index)
    if args.reset:
        index.reset()
    dev = _device(args.device)
    print(f"Index: {index.root} | device: {dev}")
    embedder = Embedder(dev)
    detector = Detector(dev)
    indexer = Indexer(index, embedder, detector, sample_fps=args.sample_fps,
                      max_frames=args.max_frames)
    t0 = __import__("time").time()
    stats = indexer.index_folder(Path(args.path), corpus_root=Path(args.path))
    elapsed = __import__("time").time() - t0
    print(f"[OK] indexé: {stats['images']} images, {stats['videos']} vidéos "
          f"(ignorés {stats['skipped']}, erreurs {stats['errors']}) en {elapsed:.1f} s")
    print("   ", index.stats())
    index.close()
    return 0


def format_search_text(query: str, results: list[dict], dt_ms: float,
                       confidence: dict) -> str:
    """Rendu texte de la commande ``search`` (avertissement de confiance inclus)."""
    lines = [f"{len(results)} résultats en {dt_ms:.0f} ms pour « {query} »"]
    if confidence.get("level") == "low":
        lines.append(
            "⚠ Correspondance ténue : meilleur score "
            f"{confidence['top_score']:.3f} sous le repère "
            f"{confidence['threshold']:.3f} (résultats affichés).")
    for i, r in enumerate(results, 1):
        ts = ""
        if r["t_start"] is not None and r["t_start"] >= 0:
            ts = (f" [{r['t_start']:.1f}s → {r['t_end']:.1f}s]"
                  if r["t_end"] != r["t_start"] else f" [{r['t_start']:.1f}s]")
        lines.append(
            f"{i:2d}. {r['score']:.3f}  {r['label']:12s} "
            f"{r['media_path']}{ts}")
    return "\n".join(lines)


def cmd_search(args) -> int:
    from .embed import Embedder

    index = Index(args.index)
    embedder = Embedder(_device(args.device))
    t0 = __import__("time").time()
    from .bench import resolve_spaces
    from .confidence import assess_confidence
    from .query import embed_query
    q, expansions = embed_query(embedder, args.query, expansion=not args.no_expand)
    results = index.search(q, top_k=args.top, fusion=args.fusion,
                           spaces=resolve_spaces(args.spaces),
                           dedup=not args.no_dedup,
                           temporal_agg=args.temporal_agg)
    dt = (__import__("time").time() - t0) * 1000
    confidence = assess_confidence(results)
    if args.json:
        print(json.dumps({"query": args.query, "expansions": expansions,
                          "confidence": confidence,
                          "ms": round(dt, 1), "results": results},
                         indent=2, ensure_ascii=False))
    else:
        print(format_search_text(args.query, results, dt, confidence))
    index.close()
    return 0


def cmd_stats(args) -> int:
    index = Index(args.index)
    print(json.dumps(index.stats(), indent=2))
    index.close()
    return 0


def cmd_bench(args) -> int:
    from .bench import (format_summary, load_queries, parse_weights, run_bench,
                        write_report)
    from .embed import Embedder

    queries = load_queries(args.queries)
    weights = parse_weights(args.weights)
    index = Index(args.index)
    embedder = Embedder(_device(args.device))
    t0 = __import__("time").time()
    report = run_bench(
        index, embedder, queries, split=args.split, top_k=args.top,
        spaces=args.spaces, fusion=args.fusion, weights=weights,
        dedup=not args.no_dedup,
        max_per_media=(args.max_per_media or None),
        expansion=not args.no_expand,
        temporal_agg=args.temporal_agg,
        temporal_window=args.temporal_window)
    report["elapsed_s"] = round(__import__("time").time() - t0, 2)
    lines = [format_summary(report)]
    if not args.summary:
        for q in report["queries"]:
            lines.append(
                f"  [{q['id']:2}] {q['query']!r:55s} "
                f"{'OK ' if q['hit@5'] else 'MISS'} rank={q['first_hit_rank']} "
                f"R@10={q['recall_targets@10']*100:.0f}% ap={q['ap']:.2f} "
                f"dup={q['duplicates']*100:.0f}%")
    print("\n".join(lines))
    if args.out:
        write_report(report, args.out)
        print(f"Rapport JSON: {args.out}")
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    index.close()
    return 0


def cmd_serve(args) -> int:
    from .web import serve
    serve(index_dir=Path(args.index), host=args.host, port=args.port,
          open_browser=not args.no_browser, device=_device(args.device))
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="findme", description="Recherche visuelle locale par langage naturel.")
    ap.add_argument("--version", action="version", version=f"findme {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    ix = sub.add_parser("index", help="Indexer un dossier d'images et de vidéos")
    ix.add_argument("path", nargs="?", default=str(CORPUS_DIR))
    ix.add_argument("--index", default=str(INDEX_DIR))
    ix.add_argument("--reset", action="store_true")
    ix.add_argument("--device", choices=["auto", "cuda", "cpu"], default="auto")
    ix.add_argument("--sample-fps", type=float, default=SAMPLE_FPS)
    ix.add_argument("--max-frames", type=int, default=None)
    ix.set_defaults(func=cmd_index)

    se = sub.add_parser("search", help="Chercher dans l'index")
    se.add_argument("query")
    se.add_argument("--top", type=int, default=DEFAULT_TOP)
    se.add_argument("--index", default=str(INDEX_DIR))
    se.add_argument("--device", choices=["auto", "cuda", "cpu"], default="auto")
    se.add_argument("--fusion", choices=["max", "weighted", "context", "rrf", "zscore"],
                    default="context")
    se.add_argument("--spaces", choices=["both", "object", "frame"], default="both")
    se.add_argument("--no-dedup", action="store_true")
    se.add_argument("--no-expand", action="store_true",
                    help="désactive l'expansion locale FR→EN de la requête")
    se.add_argument("--temporal-agg", choices=["gauss", "none"], default=None,
                    help="agrégation temporelle des frames vidéo (défaut config)")
    se.add_argument("--json", action="store_true")
    se.set_defaults(func=cmd_search)

    bn = sub.add_parser("bench", help="Évaluer la recherche sur benchmark/v2/queries.json")
    bn.add_argument("--queries", default="benchmark/v2/queries.json")
    bn.add_argument("--index", default=str(INDEX_DIR))
    bn.add_argument("--split", choices=["all", "dev", "test"], default="all")
    bn.add_argument("--top", type=int, default=10)
    bn.add_argument("--spaces", choices=["both", "object", "frame"], default="both")
    bn.add_argument("--fusion", choices=["max", "weighted", "context", "rrf", "zscore"],
                    default="context")
    bn.add_argument("--weights", default=None,
                    help='poids de fusion, ex. "object=0.65,context=0.35,frame=1.0"')
    bn.add_argument("--no-dedup", action="store_true")
    bn.add_argument("--max-per-media", type=int, default=DEFAULT_MAX_PER_MEDIA,
                    help="segments maximum par média (0 = illimité)")
    bn.add_argument("--no-expand", action="store_true",
                    help="désactive l'expansion locale FR→EN")
    bn.add_argument("--temporal-agg", choices=["gauss", "none"], default=None,
                    help="agrégation temporelle des frames vidéo (défaut config)")
    bn.add_argument("--temporal-window", type=float, default=None,
                    help=f"demi-fenêtre temporelle en s (défaut {TEMPORAL_WINDOW})")
    bn.add_argument("--device", choices=["auto", "cuda", "cpu"], default="auto")
    bn.add_argument("--out", default=None, help="écrit le rapport JSON détaillé")
    bn.add_argument("--summary", action="store_true", help="masque le détail par requête")
    bn.add_argument("--json", action="store_true", help="imprime aussi le JSON complet")
    bn.set_defaults(func=cmd_bench)

    st = sub.add_parser("stats", help="Statistiques de l'index")
    st.add_argument("--index", default=str(INDEX_DIR))
    st.set_defaults(func=cmd_stats)

    sv = sub.add_parser("serve", help="Interface web locale")
    sv.add_argument("--index", default=str(INDEX_DIR))
    sv.add_argument("--host", default="127.0.0.1")
    sv.add_argument("--port", type=int, default=8765)
    sv.add_argument("--device", choices=["auto", "cuda", "cpu"], default="auto")
    sv.add_argument("--no-browser", action="store_true")
    sv.set_defaults(func=cmd_serve)
    return ap


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (ValueError, FileNotFoundError) as exc:
        print(f"Erreur: {exc}")
        return 1
    except KeyboardInterrupt:
        print("\nArrêt.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
