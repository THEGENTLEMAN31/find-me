"""Chemins et constantes de Find-me."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORPUS_DIR = ROOT / "corpus"
INDEX_DIR = ROOT / "index"
WEBUI_DIR = Path(__file__).resolve().parent / "webui"

__version__ = "0.3.0"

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
CROP_MAX_SIDE = 240
CROP_JPEG_QUALITY = 62
FRAME_MAX_SIDE = 192
FRAME_JPEG_QUALITY = 55

# Recherche / dédoublonnage
SEARCH_SPACES = ("object", "frame")
DEDUP_GAP = 2.0
# Diversification : un seul meilleur extrait par média dans le top-k (mesuré sur dev).
DEFAULT_MAX_PER_MEDIA = 1
DEFAULT_TOP = 20

# Schéma logique de l'index (à incrémenter si la structure/les espaces changent)
INDEX_SCHEMA_VERSION = 3
# Vecteurs normalisés L2 stockés en int8 (1 octet/dimension) : ~2× plus compact
# que float16 pour un impact cosinus mesuré négligeable.
VECTOR_SCALE = 127.0
QUERY_EXPANSION_WEIGHT = 0.7  # poids de la variante anglaise quand activée

# Agrégation temporelle des frames vidéo : lissage gaussien sur une fenêtre de
# ±TEMPORAL_WINDOW secondes (sigma TEMPORAL_SIGMA), appliqué aux scores bruts
# des frames avant fusion. Atténue les pics isolés d'une seule frame et renforce
# les scènes présentes sur plusieurs frames voisines ; les images fixes ne sont
# pas concernées. Mesuré sur dev (R@1 84 -> 88 %, R@5 98 -> 100 %).
TEMPORAL_AGG = "gauss"       # "gauss" ou "none"
TEMPORAL_WINDOW = 2.0        # demi-fenêtre en secondes
TEMPORAL_SIGMA = 1.0         # écart-type gaussien en secondes

# Indice de confiance doux : sous ce score de meilleure correspondance, l'API
# signale une « correspondance ténue » sans supprimer de résultat. Seuil
# indicatif observé sur dev (positifs/négatifs), pas une probabilité calibrée.
LOW_CONFIDENCE_SCORE = 0.125
