#!/usr/bin/env bash
# Démo Find-me reproductible en une commande : environnement, corpus exact,
# index (si absent), bench dev puis interface web locale.
set -euo pipefail
cd "$(dirname "$0")/.."

PY=./.venv/bin/python
if [ ! -x "$PY" ]; then
  echo "[1/5] Création de l'environnement virtuel (.venv)..."
  python3 -m venv .venv
  ./.venv/bin/python -m pip install --upgrade pip
  ./.venv/bin/python -m pip install -r requirements.txt
fi

if [ ! -f corpus/manifest.json ] || [ "$(find corpus/images -maxdepth 1 -type f 2>/dev/null | wc -l)" -lt 160 ]; then
  echo "[2/5] Téléchargement du corpus exact (Wikimedia Commons, ~220 Mo)..."
  "$PY" scripts/fetch_corpus.py --manifest benchmark/corpus_manifest.json --sleep 0.5
else
  echo "[2/5] Corpus déjà présent."
fi

if [ ! -f index/findme.db ]; then
  echo "[3/5] Indexation locale (détection, suivi, SigLIP 2)..."
  "$PY" -m findme.cli index corpus --device auto
else
  echo "[3/5] Index déjà présent."
fi

if [ "${FINDME_SKIP_BENCH:-0}" != "1" ]; then
  echo "[4/5] Évaluation de référence (dev) :"
  "$PY" -m findme.cli bench --split dev --summary --device auto
else
  echo "[4/5] Bench ignoré (FINDME_SKIP_BENCH=1)."
fi

echo "[5/5] Interface web locale (Ctrl+C pour arrêter)"
exec "$PY" -m findme.cli serve --device auto "$@"
