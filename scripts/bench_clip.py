#!/usr/bin/env python
"""Baseline CLIP ViT-B/32 sur les mêmes segments et le même protocole que SigLIP 2.

Le script copie l'index dans un dossier temporaire (jamais l'index de production),
ré-encode les vignettes de chaque segment avec ``openai/clip-vit-base-patch32``
puis ré-exécute le harnais ``findme.bench`` (mêmes requêtes, mêmes cibles, même
fusion et même dédoublonnage). CLIP est entraîné en anglais : les métriques sont
reportées à la fois sur les requêtes françaises brutes et sur leur traduction
anglaise (``benchmark/queries_en.json``).

Usage : ``./.venv/bin/python scripts/bench_clip.py`` (GPU CUDA conseillé).
"""
from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import cv2
import numpy as np
import torch
from transformers import CLIPModel, CLIPProcessor

from findme.bench import load_queries, run_bench
from findme.index import Index

MODEL = "openai/clip-vit-base-patch32"
CONFIGS = {
    "frame-only": dict(spaces="frame", fusion="max"),
    "object-only": dict(spaces="object", fusion="max"),
    "both-max": dict(spaces="both", fusion="max"),
    "context-0.6-0.4": dict(spaces="both", fusion="context",
                            weights={"object": 0.6, "context": 0.4, "frame": 1.0}),
}


def _features(out):
    return out.pooler_output if hasattr(out, "pooler_output") else out


def _normalize(x: torch.Tensor) -> torch.Tensor:
    return x / x.norm(dim=-1, keepdim=True).clamp_min(1e-12)


class CLIPText:
    def __init__(self, model, processor, device):
        self.model = model
        self.processor = processor
        self.device = device
        self.model_name = MODEL
        self.dim = 512

    @torch.inference_mode()
    def embed_text(self, texts):
        inp = self.processor(text=list(texts), padding=True, truncation=True,
                             max_length=77, return_tensors="pt").to(self.device)
        feats = _normalize(_features(self.model.get_text_features(**inp)).float())
        return feats.cpu().numpy().astype(np.float32)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", default="index")
    ap.add_argument("--queries", default="benchmark/queries.json")
    ap.add_argument("--translations", default="benchmark/queries_en.json")
    ap.add_argument("--out", default="benchmark/results/clip-vit-b32.json")
    args = ap.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.float16 if device == "cuda" else torch.float32
    processor = CLIPProcessor.from_pretrained(MODEL)
    model = CLIPModel.from_pretrained(MODEL).eval().to(device=device, dtype=dtype)

    source = Path(args.index)
    with tempfile.TemporaryDirectory(prefix="findme-clip-") as tmp:
        work = Path(tmp) / "index"
        shutil.copytree(source, work)
        db = sqlite3.connect(work / "findme.db")
        rows = db.execute("SELECT id, crop FROM segments ORDER BY id").fetchall()
        batch, ids = [], []
        done = 0
        for sid, crop in rows:
            path = source / "crops" / crop
            img = cv2.imread(str(path))
            if img is None:
                raise SystemExit(f"vignette manquante: {path}")
            batch.append(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
            ids.append(int(sid))
            if len(batch) >= 32:
                inp = processor(images=batch, return_tensors="pt").to(device)
                inp = {k: (v.to(dtype) if v.is_floating_point() else v)
                       for k, v in inp.items()}
                with torch.inference_mode():
                    vecs = _normalize(_features(model.get_image_features(**inp)).float())
                    vecs = vecs.cpu().numpy().astype(np.float32)
                for sid2, vec in zip(ids, vecs):
                    space = db.execute(
                        "SELECT space FROM vectors WHERE seg_id=?", (sid2,)).fetchone()[0]
                    db.execute("UPDATE vectors SET data=? WHERE seg_id=? AND space=?",
                               (vec.astype(np.float16).tobytes(), sid2, space))
                done += len(ids)
                batch, ids = [], []
                if done % 320 == 0:
                    print(f"  images {done}/{len(rows)}", flush=True)
        if batch:
            inp = processor(images=batch, return_tensors="pt").to(device)
            inp = {k: (v.to(dtype) if v.is_floating_point() else v)
                   for k, v in inp.items()}
            with torch.inference_mode():
                vecs = _normalize(_features(model.get_image_features(**inp)).float())
                vecs = vecs.cpu().numpy().astype(np.float32)
            for sid2, vec in zip(ids, vecs):
                space = db.execute(
                    "SELECT space FROM vectors WHERE seg_id=?", (sid2,)).fetchone()[0]
                db.execute("UPDATE vectors SET data=? WHERE seg_id=? AND space=?",
                           (vec.astype(np.float16).tobytes(), sid2, space))
        db.execute("UPDATE meta SET value=? WHERE key='embedding_model'", (MODEL,))
        db.execute("UPDATE meta SET value=? WHERE key='embedding_dim'", ("512",))
        db.commit()
        db.close()

        idx = Index(work)
        queries = load_queries(args.queries)
        translations = json.loads(Path(args.translations).read_text())["translations"]
        queries_en = [dict(q, query=translations[str(q["id"])]) for q in queries]

        text_model = CLIPText(model, processor, device)
        report = {
            "description": (
                "Baseline CLIP ViT-B/32 (openai/clip-vit-base-patch32) ré-encodée "
                "sur les mêmes segments/crops que l'index Find-me. Requêtes FR "
                "brutes et traductions EN ; protocole D-004 (20 dev / 20 test)."),
            "model": MODEL, "device": device, "configs": {},
        }
        for name, kwargs in CONFIGS.items():
            entry = {}
            for split in ("dev", "test"):
                rep = run_bench(idx, text_model, queries, split=split, top_k=10,
                                **kwargs)
                rep_en = run_bench(idx, text_model, queries_en, split=split,
                                   top_k=10, **kwargs)
                entry[split] = {"fr": rep["summary"], "en": rep_en["summary"]}
                s, se = rep["summary"], rep_en["summary"]
                print(f"{name:16s} {split:4s} FR R@1={s['R@1']*100:5.1f} "
                      f"R@5={s['R@5']*100:5.1f} mAP={s['mAP@10']*100:5.1f} | "
                      f"EN R@1={se['R@1']*100:5.1f} R@5={se['R@5']*100:5.1f} "
                      f"mAP={se['mAP@10']*100:5.1f}", flush=True)
            report["configs"][name] = entry
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n")
        print("Rapport:", out)
        idx.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
