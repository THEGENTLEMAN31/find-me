# Find-me

**Recherche visuelle locale par langage naturel dans des images et des vidéos.**

Find-me indexe un dossier mixte de photos et de vidéos, puis répond en français ou en
anglais à des requêtes comme « une femme en robe rouge » ou « des bus et des voitures à
un carrefour ». Chaque résultat est un **segment** : vignette, fichier source, timestamp
(et lecteur vidéo qui saute au bon moment). Tout tourne **localement** sur une puce
grand public (4 Go de VRAM), sans cloud, sans reconnaissance faciale et sans ReID.

![Accueil de Find-me](docs/screenshots/01-accueil.png)

## Démarrage rapide

Prérequis : Python 3.12 ou plus, `ffmpeg`, ~3 Go d'espace disque pour les poids et le corpus
(un GPU CUDA est fortement conseillé ; le CPU reste possible avec `--device cpu`).

```bash
./scripts/demo.sh
```

Cette commande unique crée le venv si besoin, télécharge le corpus exact depuis
Wikimedia Commons (s'il manque), construit l'index, lance le bench de référence sur
`dev`, puis ouvre l'interface sur <http://127.0.0.1:8765>. Options utiles :
`FINDME_SKIP_BENCH=1 ./scripts/demo.sh`, ou `./scripts/demo.sh --no-browser --port 8765`.

> **100 % local à l'exécution** : une fois les poids SigLIP 2 / Faster R-CNN et le corpus
> présents dans le cache local, aucune requête réseau n'est effectuée. Le tout premier
> lancement télécharge les poids du modèle (étape d'installation) si le cache Hugging
> Face est vide ; le serveur web n'appelle aucun CDN ni service externe.

### Commandes utiles

```bash
# Construire / mettre à jour l'index (incrémental par SHA-1, atomique par média)
./.venv/bin/python -m findme.cli index corpus

# Rechercher en ligne de commande (JSON disponible avec --json)
./.venv/bin/python -m findme.cli search "une femme en robe rouge" --top 20
./.venv/bin/python -m findme.cli search "une foule dans une rue" --spaces frame --json

# Évaluer le jeu de 40 requêtes (20 dev / 20 test)
./.venv/bin/python -m findme.cli bench --split test --summary
./.venv/bin/python -m findme.cli bench --split dev --fusion max --spaces frame

# Interface web locale
./.venv/bin/python -m findme.cli serve --host 127.0.0.1 --port 8765

# Statistiques de l'index
./.venv/bin/python -m findme.cli stats
```

Le corpus exact peut être retéléchargé seul avec
`./.venv/bin/python scripts/fetch_corpus.py --manifest benchmark/corpus_manifest.json`
(les crédits et licences de chaque fichier sont dans [`docs/CREDITS.md`](docs/CREDITS.md)).

## Aperçu de l'interface

| Résultats | Modale image | Modale vidéo |
|---|---|---|
| ![Résultats](docs/screenshots/02-resultats.png) | ![Modale image](docs/screenshots/03-modale-image.png) | ![Modale vidéo](docs/screenshots/04-modale-video.png) |

L'interface est une page statique sans framework ni CDN, servie par un serveur HTTP
Python stdlib : recherche avec états chargement/erreur/vide, filtres (type de média,
espace objet/frame, libellé, tri), facettes, URL partageable et historique, modale
accessible (focus trap, `inert`, clavier ←/→/Échap, copie de lien/timestamp/chemin),
lecteur vidéo avec seek sur le meilleur instant, lecture bornée et boucle du segment,
et en-têtes de sécurité (CSP `default-src 'self'`). Voir [`docs/DECISIONS.md`](docs/DECISIONS.md)
(D-005) pour l'audit UX et les correctifs.

## Résultats mesurés

Environnement de mesure : RTX 3050 Laptop 4 Go, 38 Go RAM, PyTorch 2.14 (CUDA 13.0),
transformers 5.27, OpenCV 5.0, 158 images + 14 vidéos (11 min 53 s de vidéo). Index final :
2 429 segments (1 550 objets, 879 frames), 23,45 Mo.

### Qualité de recherche (protocole D-004)

Fusion par défaut `context` (objet 0,6 + frame parente 0,4), dédoublonnage activé,
40 requêtes annotées (20 `dev` pour régler, 20 `test` évaluées à la fin). Un hit est un
résultat qui recoupe la cible (± 2 s pour les vidéos, cibles images exhaustives).

| Split | R@1 | R@5 | R@10 | mAP@10 | Doublons@10 | Erreur temp. médiane | Latence médiane |
|---|---:|---:|---:|---:|---:|---:|---:|
| **dev (20)** | 90,0 % | 95,0 % | 100,0 % | 0,825 | 0,0 % | 0,0 s (n=12) | 26,2 ms |
| **test (20)** | **80,0 %** | **95,0 %** | 95,0 % | **0,707** | **0,0 %** | **0,0 s** (n=13) | **25,9 ms** (p95 28,4 ms) |
| Cible SPEC (§6) | ≥ 50 % | ≥ 80 % | — | ≥ 0,50 | ≤ 15 % | ≤ 3 s | ≤ 1 s |

Comparaisons `dev`/`test` (mêmes 40 requêtes) :

| Configuration | Split | R@1 | R@5 | mAP@10 | Doublons@10 |
|---|---|---:|---:|---:|---:|
| Frame entière seule (`frame-only`) | test | 80,0 % | 90,0 % | 0,701 | 0,0 % |
| Objets seuls (`object-only`) | test | 55,0 % | 85,0 % | 0,563 | 0,0 % |
| Fusion max sans dédoublonnage | test | 70,0 % | 95,0 % | 0,640 | **42,0 %** |
| Fusion max + dédoublonnage | test | 70,0 % | 95,0 % | 0,664 | 0,0 % |
| **Contexte 0,6/0,4 + dédoublonnage** | test | **80,0 %** | **95,0 %** | **0,707** | **0,0 %** |

La fusion contexte et le dédoublonnage sont réglés uniquement sur `dev` (grille complète
dans [`TECHNICAL.md`](TECHNICAL.md)). Baseline CLIP ViT-B/32 ré-encodée sur
les mêmes segments : sur requêtes françaises brutes, CLIP plafonne à 65 % R@1 / 70 % R@5
(test) car il est entraîné en anglais ; avec traduction anglaise, il atteint 80 % R@1 /
85 % R@5 / mAP 0,703 en fusion contexte, contre 80 % / 95 % / 0,707 pour SigLIP 2
(multilingue, français natif). Détails et limites dans `TECHNICAL.md`.

### Performance et robustesse

| Critère | Cible SPEC | Mesure | Statut |
|---|---|---|---|
| Indexation 1 h de vidéo | ≤ 5 min | **56,3 s** pour 158 images + 11,9 min vidéo, soit **4,7 min/h** (décodage ffmpeg CUDA, inférence comprise) | ✅ |
| Latence requête | ≤ 1 s | **25,9 ms** médian (p95 28,4 ms) à chaud, embedding compris ; 30–39 ms en top 20 | ✅ |
| Pic VRAM | ≤ 3,5 Go | **0,94 Go** alloués / 1,04 Go réservés (pic torch) | ✅ |
| Taille d'index | ≤ 50 Mo / h vidéo | 23,45 Mo pour le corpus mixte ; extrapolation vidéo seule ≈ **71 Mo/h** | ❌ écart documenté |
| Déterminisme | même ordre | tri `(-score, seg_id)`, testé | ✅ |
| Robustesse | 20 entrées variées | test synthétique 16 images + 4 vidéos, 0 erreur | ✅ |
| Tests / CI | ≥ 35 verts, CI sans GPU | **71 tests** pytest, workflow GitHub Actions CPU | ✅ |
| 100 % local | aucune requête réseau | CLI/web sans appel externe ; poids via cache local | ✅ |

**Écarts assumés** (détaillés dans [`TECHNICAL.md`](TECHNICAL.md)) : le corpus
de démonstration fait 158 images + 14 vidéos (11,9 min) au lieu de 2–5 h + ~500 images ;
l'index dépasse la cible de taille par heure ; le démarrage à froid du CLI (imports +
chargement du modèle) prend ~10 s hors latence de requête ; les requêtes de scène
(« taxi dans une rue animée », « personnes qui attendent sur un trottoir ») restent les
points faibles (7 requêtes test sous 0,6 d'AP, dont 1 non trouvée). Aucun réglage n'a été
fait sur le split test.

## Architecture

```
corpus/ (images + vidéos, créditées) ──► findme/cli.py index
                                            │
        Faster R-CNN MobileNetV3 320 ───────┤ détection (images + frames échantillonnées)
        tracker IoU maison ─────────────────┤ pistes vidéo ≤ 30 s, 1 img/s + cuts ffmpeg
        SigLIP 2 ViT-B/16-256 (fp16) ───────┤ embeddings objet + frame (2 espaces)
                                            ▼
                             index/ SQLite + vecteurs fp16 + vignettes JPEG
                                            │
       requête texte ─► SigLIP 2 ─► fusion context/max/weighted/rrf/zscore
                                            ├─► CLI (search --json)
                                            └─► serveur HTTP local + webui/ (HTML/CSS/JS)
```

- `findme/index.py` : schéma SQLite, indexation incrémentale/atomique, décodage vidéo
  ffmpeg (CUDA si disponible, repli OpenCV), recherche filtrée, fusion, dédoublonnage.
- `findme/detect.py`, `findme/embed.py`, `findme/tracking.py` : détecteur, SigLIP 2,
  tracker IoU.
- `findme/bench.py` : métriques (R@k, mAP@10 multi-cibles, doublons, erreur temporelle,
  latences), validation du jeu de requêtes, rapports JSON.
- `findme/web.py` + `findme/webui/` : serveur local (Range/HEAD/streaming, validation,
  CSP, verrou SQLite/inférence) et interface accessible.
- `benchmark/queries.json` : 40 requêtes annotées ; `benchmark/results/` : rapports JSON
  reproductibles (SigLIP 2, CLIP, avant/après).
- `scripts/demo.sh`, `scripts/fetch_corpus.py`, `scripts/bench_clip.py` : démo,
  corpus, baseline CLIP.
- `tests/` : 71 tests sans GPU ni téléchargement de poids ; `.github/workflows/ci.yml`.

## Tests et CI

```bash
./.venv/bin/python -m pytest -q
```

Les tests utilisent un faux embedder/détecteur et des vidéos synthétiques : aucun GPU ni
poids de modèle requis. La CI GitHub Actions (`.github/workflows/ci.yml`) installe
PyTorch CPU, OpenCV headless et les dépendances, lance pytest, puis vérifie les commandes
`--version` et `--help`.

## Limites connues

- Le corpus de démonstration est volontairement léger (11,9 min de vidéo, 158 images) ;
  les conclusions sur la qualité restent à confirmer sur 2–5 h et ~500 images.
- Les requêtes d'ambiance/scène (foule, rue, taxi, trottoir) et les cibles temporelles
  courtes sont moins fiables que les requêtes d'objet/attribut ; une seule requête test
  n'est pas retrouvée dans le top 10 (voir `TECHNICAL.md`).
- La taille d'index par heure de vidéo dépasse la cible de 50 Mo/h (≈ 71 Mo/h estimé) ;
  pistes non implémentées : vecteurs int8, vignettes JPEG plus petites, compression DB.
- Pas d'OCR, pas d'audio, pas de transcription, pas de VLM, pas de SAM 3, pas de
  reconnaissance faciale ni de ReID (décisions verrouillées).
- Le démarrage du CLI charge le modèle à froid (≈ 10 s) ; le serveur web charge une seule
  fois et répond ensuite en ~25 ms.
- CLIP est un baseline anglais : les traductions de `benchmark/queries_en.json` servent
  uniquement à la comparaison CLI/CLIP, jamais à la recherche Find-me.

## Cadre éthique et licences

- **Usage autorisé** : archives personnelles, médias, rushes, bibliothèques d'images,
  corpus de démonstration libres. **Interdit** : surveillance des personnes, biométrie,
  identification faciale, ReID, infractions, contenus illégaux ou sans droits.
- Find-me ne détecte que des catégories d'objets génériques (COCO) et des attributs
  visuels ; il ne stocke ni ne compare d'identité de personne.
- Aucun envoi de données à un tiers : tout reste sur la machine locale.
- Code sous licence [MIT](LICENSE). Le corpus de démonstration provient de Wikimedia
  Commons et conserve ses licences (CC BY, CC BY-SA, CC0, domaine public) : crédits
  complets dans [`docs/CREDITS.md`](docs/CREDITS.md). Les poids SigLIP 2 (Apache-2.0) et
  Faster R-CNN (BSD-3) sont soumis à leurs licences respectives.

## Documentation

- [`SPEC.md`](SPEC.md) — contrat du projet et critères d'acceptation.
- [`TECHNICAL.md`](TECHNICAL.md) — protocole, mesures, avant/après, écarts.
- [`docs/DECISIONS.md`](docs/DECISIONS.md) — décisions D-001 à D-006 et sources.
- [`docs/CREDITS.md`](docs/CREDITS.md) — crédits et licences du corpus.
- `benchmark/results/` — résultats JSON détaillés (par requête, par configuration).
