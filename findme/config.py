"""Chemins et constantes de Find-me."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORPUS_DIR = ROOT / "corpus"
INDEX_DIR = ROOT / "index"
WEBUI_DIR = Path(__file__).resolve().parent / "webui"

__version__ = "0.2.0"

SIGLIP_MODEL = "google/siglip2-base-patch16-256"
EMBED_DIM = 768
EMBED_BATCH = 16

SAMPLE_FPS = 1.0
SCENE_CUTS = True
# Différence moyenne (0-255) sur une miniature en niveaux de gris pour détecter
# un changement de plan ; évite de ré-échantillonner deux fois le même instant.
SCENE_CUT_THRESHOLD = 34.0
SCENE_CUT_MIN_GAP = 0.35
# Décodage vidéo rapide : ffmpeg (CUDA si disponible) échantillonne 1 image/s +
# changements de plan (score `scene` ffmpeg dans [0,1]) au lieu de décoder et
# redimensionner chaque frame en Python. Fallback OpenCV si ffmpeg absent/échec.
FFMPEG_SCENE_THRESHOLD = 0.3

DETECT_SCORE = 0.45
DETECT_MAX = 20
IOU_THRESHOLD = 0.3
TRACK_MAX_MISS = 2
TRACK_MAX_GAP = 2.6  # secondes sans détection avant de clore une piste
MAX_TRACK_SECONDS = 30.0
MIN_TRACK_HITS = 2
MIN_SINGLE_SCORE = 0.90  # une détection isolée n'est gardée que si très sûre
CROP_MIN_SIDE = 12
CROP_MAX_SIDE = 320
CROP_JPEG_QUALITY = 80
FRAME_MAX_SIDE = 256
FRAME_JPEG_QUALITY = 72

# Recherche / dédoublonnage
SEARCH_SPACES = ("object", "frame")
DEDUP_GAP = 2.0
DEFAULT_TOP = 20

# Schéma logique de l'index (à incrémenter si la structure/les espaces changent)
INDEX_SCHEMA_VERSION = 2
