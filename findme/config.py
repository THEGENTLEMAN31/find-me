"""Chemins et constantes de Find-me."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORPUS_DIR = ROOT / "corpus"
INDEX_DIR = ROOT / "index"
WEBUI_DIR = Path(__file__).resolve().parent / "webui"

SIGLIP_MODEL = "google/siglip2-base-patch16-256"
EMBED_DIM = 768

SAMPLE_FPS = 1.0
DETECT_SCORE = 0.45
IOU_THRESHOLD = 0.3
TRACK_MAX_MISS = 2
MAX_TRACK_SECONDS = 30.0
CROP_MIN_SIDE = 12
CROP_MAX_SIDE = 384
