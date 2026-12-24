"""Interface en ligne de commande de Find-me."""
import argparse
import json
import sys
from pathlib import Path

from .config import CORPUS_DIR, INDEX_DIR, SAMPLE_FPS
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


def cmd_search(args) -> int:
    from .embed import Embedder

    index = Index(args.index)
    embedder = Embedder(_device(args.device))
    t0 = __import__("time").time()
    q = embedder.embed_text([args.query])
    results = index.search(q, top_k=args.top)
    dt = (__import__("time").time() - t0) * 1000
    if args.json:
        print(json.dumps({"query": args.query, "ms": round(dt, 1), "results": results},
                         indent=2, ensure_ascii=False))
    else:
        print(f"{len(results)} résultats en {dt:.0f} ms pour « {args.query} »")
        for i, r in enumerate(results, 1):
            ts = ""
            if r["t_start"] is not None and r["t_start"] >= 0:
                ts = f" [{r['t_start']:.1f}s → {r['t_end']:.1f}s]" if r["t_end"] != r["t_start"] else f" [{r['t_start']:.1f}s]"
            print(f"{i:2d}. {r['score']:.3f}  {r['label']:12s} {r['media_path']}{ts}")
    index.close()
    return 0


def cmd_stats(args) -> int:
    index = Index(args.index)
    print(json.dumps(index.stats(), indent=2))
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
    ap.add_argument("--version", action="version", version="findme 0.1.0")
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
    se.add_argument("--top", type=int, default=20)
    se.add_argument("--index", default=str(INDEX_DIR))
    se.add_argument("--device", choices=["auto", "cuda", "cpu"], default="auto")
    se.add_argument("--json", action="store_true")
    se.set_defaults(func=cmd_search)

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
