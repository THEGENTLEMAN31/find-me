# Find-me

**Recherche visuelle locale par langage naturel dans des images et des vidéos.**

Find-me indexe un dossier mixte de photos et de vidéos, puis retrouve les bons extraits
à partir d'une phrase en français ou en anglais : « un tramway rouge », « un chat noir
sur un banc la nuit », « un marché aux fleurs animé dans une rue ». Chaque résultat est
un **segment** : vignette, fichier source, timestamp, boîtes d'objets détectées et
lecteur vidéo qui saute au bon instant. Tout tourne **localement** sur une puce grand
public (4 Go de VRAM), sans cloud, sans clé API, sans reconnaissance faciale ni ReID.

![Accueil de Find-me v2 — direction « salle de projection »](docs/screenshots/01-accueil.png)

## Ce qui est nouveau en v2 (0.3.0)

- **Benchmark v2 scellé** : 503 images + 78 vidéos Wikimedia Commons (1,3 Go, 2 h 05 de
  vidéo), 100 requêtes positives françaises (50 `dev` / 50 `test`, 5 catégories) et
  8 requêtes négatives séparées, cibles images exhaustives et intervalles vidéo ±2 s.
- **Moteur affiné et mesuré sur `dev`** : expansion locale FR→EN sans API, fusion
  contexte 0,6/0,4 conservée, diversification à un extrait par média, **agrégation
  temporelle gaussienne des scores vidéo** (±2 s, σ = 1 s, désactivable avec
  `--temporal-agg none`), vecteurs `int8` et vignettes compactes (index **71,4 Mo**,
  soit ~27 Mo/h de vidéo → cible ≤ 50 Mo/h tenue). Sur `dev` : R@1 **88 %**,
  R@5 **100 %**, mAP@10 **0,899**, latence médiane **87 ms**.
- **Indice de confiance doux** : sous `LOW_CONFIDENCE_SCORE=0.125`, l'API renvoie
  `confidence.level="low"` et l'interface affiche une bannière « Correspondance
  ténue » sans masquer le top-k (pas de rejet binaire). Sur `dev`, 3/4 requêtes
  négatives sont signalées, comme 5/50 positives (10 %) : #2, #8, #26 et #70 sont
  pourtant trouvées au rang 1, #65 au rang 5 — le repère signale un score bas, pas
  un échec de recherche.
- **Interface React 19 + Vite 7 + TypeScript** compilée dans `findme/webui/` et servie
  par le serveur HTTP Python local : filtres/facettes dans l'URL, overlay de bounding
  boxes sur image et vidéo, lecteur borné au segment, états chargement/erreur/vide,
  clavier et focus trap, CSP `default-src 'self'`, polices libres auto-hébergées.
- **85 tests pytest**, CI GitHub Actions (tests Python sans GPU + reconstruction du
  bundle frontend), **9 captures Playwright** desktop/mobile dans `docs/screenshots/`
  (dont la bannière de confiance, régénérables par `scripts/capture_screenshots.py`),
  audit visuel/accessibilité (**23 contrôles**) et **storyboard 16:9** +
  scénario vidéo de 90 s dans [`docs/VIDEO-SCENARIO.md`](docs/VIDEO-SCENARIO.md).
- **README, `DESIGN.md`, `TECHNICAL.md`, `docs/DECISIONS.md`, crédits** remis à jour.
  L'ancien benchmark v1 reste dans `benchmark/results/` comme historique.

## Démarrage rapide

Prérequis : Python 3.12+, `ffmpeg`, ~5 Go d'espace disque (corpus 1,3 Go, poids des
modèles, index 71 Mo). Un GPU CUDA est fortement conseillé (`--device cpu` reste
possible, plus lent).

```bash
./scripts/demo.sh
```

La commande crée le venv au besoin, télécharge le corpus v2 exact depuis Wikimedia
Commons (SHA-256 vérifiés), construit l'index local (~8 min sur RTX 3050), évalue le
split `dev`, puis ouvre l'interface sur <http://127.0.0.1:8765>. Options :
`FINDME_SKIP_BENCH=1 ./scripts/demo.sh`, ou `./scripts/demo.sh --no-browser --port 8765`.
Le split `test` n'est jamais relancé automatiquement : il est scellé et évalué une
seule fois (rapport versionné `benchmark/v2/results/test.json`).

> **100 % local à l'exécution** : une fois le corpus et les poids SigLIP 2 /
> Faster R-CNN dans le cache local, aucune requête réseau n'est effectuée par le CLI
> ni par le serveur web. Le téléchargement des poids au tout premier lancement est la
> seule étape qui demande Internet.

### Commandes utiles

```bash
# Construire / mettre à jour l'index (incrémental par SHA-1, atomique par média)
./.venv/bin/python -m findme.cli index corpus

# Rechercher (JSON disponible avec --json ; --no-expand désactive l'expansion FR→EN)
./.venv/bin/python -m findme.cli search "un tramway rouge" --top 20
./.venv/bin/python -m findme.cli search "des vélos attachés à une grille" --spaces frame --json

# Évaluer le benchmark v2 (dev pour régler ; test déjà évalué une fois)
./.venv/bin/python -m findme.cli bench --split dev --summary --out benchmark/v2/results/dev-temporal.json
./.venv/bin/python -m findme.cli bench --split dev --temporal-agg none --summary
./.venv/bin/python -m findme.cli bench --split dev --no-expand --summary
./.venv/bin/python -m findme.cli bench --split dev --max-per-media 0 --summary

# Interface web locale
./.venv/bin/python -m findme.cli serve --host 127.0.0.1 --port 8765

# Statistiques et intégrité du benchmark
./.venv/bin/python -m findme.cli stats
./.venv/bin/python -m pytest -q

# Audit visuel/accessibilité de l'interface (serveur lancé, Playwright + Chromium requis)
python3 scripts/ui_audit.py --base-url http://127.0.0.1:8765 --out-dir out/ui-audit

# Régénérer captures README et storyboard (serveur lancé, corpus/index v2 présents ;
# scénarios, requêtes de démo et liens profonds seg=… liés au corpus v2 scellé)
python3 scripts/capture_screenshots.py --base-url http://127.0.0.1:8765 --out-dir docs/screenshots
python3 scripts/make_storyboard.py --base-url http://127.0.0.1:8765 --out-dir docs/storyboard
```

Le corpus v2 peut être retéléchargé seul avec
`./.venv/bin/python scripts/fetch_corpus.py --manifest benchmark/v2/corpus_manifest.json`
(chaque fichier est vérifié par SHA-256 ; crédits et licences dans
[`docs/CREDITS.md`](docs/CREDITS.md)). Le manifeste v2 a pour SHA-256
`f9990b44…5a6c26a` et le jeu de requêtes scellé `7a58c81e…320d5f93ca`
([`benchmark/v2/SEALED.json`](benchmark/v2/SEALED.json)).

## Aperçu de l'interface

| Résultats | Modale image — boîtes | Modale vidéo — overlay |
|---|---|---|
| ![Résultats](docs/screenshots/02-resultats.png) | ![Modale image](docs/screenshots/03-modale-image.png) | ![Modale vidéo](docs/screenshots/04-modale-video.png) |

| État vide | Confiance faible | Mobile — accueil | Mobile — résultats |
|---|---|---|---|
| ![État vide](docs/screenshots/05-etat-vide.png) | ![Confiance faible](docs/screenshots/09-confiance-faible.png) | ![Mobile accueil](docs/screenshots/06-mobile.png) | ![Mobile résultats](docs/screenshots/07-mobile-resultats.png) |

| Mobile — modale | Storyboard vidéo (9 planches 1920×1080) |
|---|---|
| ![Mobile modale](docs/screenshots/08-mobile-modale.png) | ![Titre du storyboard](docs/storyboard/01-titre.png) |

L'interface suit la direction artistique « **salle de projection** » décrite dans
[`DESIGN.md`](DESIGN.md) : fonds vert-noir, ambre pour l'action et les scores, menthe
pour le contexte et les boîtes, typographies libres **Bricolage Grotesque**,
**Instrument Sans** et **IBM Plex Mono** auto-hébergées ([`docs/FONTS.md`](docs/FONTS.md),
OFL 1.1). Fonctionnalités :

- recherche avec états chargement (squelette + barre), erreur (reprise) et vide ;
- filtres type de média, espace indexé, libellé détecté, tri et nombre de résultats ;
  facettes cliquables ; chaque filtre est dans l'URL et l'historique navigateur ;
- **overlay SVG de bounding boxes** dans la modale image et vidéo (boîte du segment
  sélectionné + option « toutes les boîtes de la frame »), liste des boîtes cliquable ;
- lecteur vidéo maîtrisé : pas d'autoplay sonore, seek sur `t_best`, « Lire le
  segment » borné, « Boucle dans le segment », repli si format non lisible ;
- accessibilité : `role=dialog`, `aria-modal`, fond `inert`, focus piégé et restauré,
  Échap / ← / →, lien d'évitement, `/` pour la recherche, annonces `aria-live`,
  contrastes ≥ 4,5:1, `prefers-reduced-motion` ;
- **indice de confiance doux** : bannière « Correspondance ténue » (score le plus haut
  sous 0,125) sans masquer les résultats, annoncée en `role="status"` ;
- aucune ressource distante : CSP `default-src 'self'`, polices et bundle locaux.

Le frontend source vit dans [`frontend/`](frontend/) (React + Vite + TypeScript, zéro
routeur ou bibliothèque UI). Le bundle compilé est versionné dans `findme/webui/` pour
que la démo n'exige pas Node à l'exécution ; pour reconstruire :

```bash
cd frontend && npm ci && npm run build   # écrit ../findme/webui/
```

## Résultats mesurés — benchmark v2

Environnement : RTX 3050 Laptop 4 Go, 38 Go RAM, PyTorch 2.14 (CUDA 13.0),
transformers 5.27, OpenCV 5.0, ffmpeg 9.1. Index : **14 716 segments**
(6 474 objets + 8 242 frames), 14 716 vecteurs `int8` 768 d, 71,37 Mo.

### Corpus et protocole

| Élément | Valeur |
|---|---|
| Corpus v2 | 503 images (120,9 Mo) + 78 vidéos (1 182,6 Mo) = 581 médias, 1 303,4 Mo, 7 505,8 s de vidéo (~2 h 05), 33 thèmes |
| Requêtes positives | 100 en français : 50 `dev` + 50 `test`, 5 catégories × 10 par split (`objet_attribut`, `scene`, `action`, `relation`, `complexe`) |
| Requêtes négatives | 8 séparées (4 `dev` / 4 `test`), sans cible dans le corpus, hors R@k/mAP |
| Cibles | 214 au total (109 `dev`, 105 `test`) : 182 images exhaustives + 32 intervalles vidéo ; 189 médias distincts |
| Hit | même média ; pour une vidéo, recoupement de `[t0 − 2 s, t1 + 2 s]` |
| Métriques | R@1, R@5, R@10, mAP@10 multi-cibles, doublons@10, erreur temporelle médiane, rappel des cibles vidéo, IC 95 % bootstrap (2 000 tirages), latences à chaud |
| Scellement | `benchmark/v2/SEALED.json` (SHA-256 requêtes + manifeste corpus) ; `test` évalué une seule fois après gel du moteur |

### Qualité de recherche

| Split | R@1 | R@5 | R@10 | mAP@10 | Doublons@10 | Erreur temp. médiane | Requêtes sans hit@10 | Latence médiane (p95) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **dev (50)** — agrégation temporelle | **88,0 %** | **100,0 %** | **100,0 %** | **0,899** | 0,0 % | 0,0 s (n=13) | **0** | **87,3 ms** (92,2 ms) |
| dev (50) — sans agrégation temporelle | 84,0 % | 98,0 % | 100,0 % | 0,871 | 0,0 % | 0,0 s (n=13) | 0 | 87,9 ms (130,2 ms) |
| **test (50)** — évalué une seule fois, avant l'agrégation temporelle | **64,0 %** | **92,0 %** | **96,0 %** | **0,691** | **0,0 %** | **0,0 s** (n=18) | **2** | **86,0 ms** (120,1 ms) |
| IC 95 % — dev (temporel) | [78,0–96,0] | [100–100] | [100–100] | [0,843–0,951] | — | — | — | — |
| IC 95 % — test (scellé) | [50,0–76,0] | [84,0–98,0] | [90,0–100] | [0,589–0,783] | — | — | — | — |

Rapports : `benchmark/v2/results/dev-temporal.json` (configuration retenue),
`dev-no-temporal.json` (ablation), `dev.json` (configuration antérieure),
`test.json` (scellé). **Le split `test` n'a pas été relancé** après l'agrégation
temporelle ni après l'indice de confiance : ses chiffres restent ceux de la
configuration gelée, évaluée une seule fois. Rappel moyen des cibles vidéo@10 :
1,00 (`dev`), 0,972 (`test`). Les intervalles de confiance larges (n=50) invitent à
lire l'écart dev/test comme une variance d'échantillonnage et une difficulté accrue
des requêtes `test`, pas comme un réglage caché.

### Résultats par catégorie

| Catégorie | n / split | dev (temporel) R@1 / R@5 / mAP@10 | test (scellé) R@1 / R@5 / mAP@10 |
|---|---:|---|---|
| `objet_attribut` | 10 + 10 | 100 % / 100 % / 0,993 | 70 % / 90 % / 0,764 |
| `scene` | 10 + 10 | 90 % / 100 % / 0,926 | 50 % / 100 % / 0,657 |
| `action` | 10 + 10 | 80 % / 100 % / 0,853 | 70 % / 100 % / 0,729 |
| `relation` | 10 + 10 | 90 % / 100 % / 0,920 | 70 % / 90 % / 0,684 |
| `complexe` | 10 + 10 | 80 % / 100 % / 0,802 | 60 % / 80 % / 0,622 |

Les requêtes d'objet + attribut et de mise en relation restent les plus solides ; les
scènes génériques et les requêtes complexes (plusieurs contraintes, longs extraits
vidéo) sont les points faibles. 14 requêtes `test` ont un AP < 0,5 et 2 ne trouvent
aucune cible dans le top 10 : « un bus suivi par une voiture noire » (#73) et « des
chevaux montés par des cavaliers » (#91). Détail par requête dans
`benchmark/v2/results/test.json` et analyse dans [`TECHNICAL.md`](TECHNICAL.md).

### Requêtes négatives (calibration)

| Split | FP@1 | FP@5 | FP@10 | Score max médian | Signalées « confiance faible » |
|---|---:|---:|---:|---:|---:|
| dev (n=4, temporel) | 100 % | 100 % | 100 % | 0,122 | **75 %** (3/4) |
| test (n=4, scellé) | 100 % | 100 % | 100 % | 0,112 | non mesuré (rapport antérieur) |

Le moteur ne comporte **pas de rejet binaire** : toute requête renvoie un top-k. Un
**indice de confiance doux** (`LOW_CONFIDENCE_SCORE=0.125`) signale les recherches dont
le meilleur score (arrondi à 3 décimales comme à l'affichage) reste sous le repère :
3/4 négatives `dev` (0,119–0,123) et 5/50 positives `dev` (10 % : #2, #8, #26, #70
trouvées au rang 1, #65 au rang 5) sont signalées ; la 4e négative (0,144) reste
`normal`. L'interface affiche la bannière sans masquer les résultats, le CLI texte
affiche le même avertissement, et le split `test` n'a pas été réévalué avec ce réglage.

### Ablations mesurées sur `dev` uniquement

| Configuration (`dev`, 50 positives) | R@1 | R@5 | R@10 | mAP@10 | Sans hit@10 | Recherche médiane |
|---|---:|---:|---:|---:|---:|---:|
| Sans expansion FR→EN (contexte 0,6/0,4, 1/média) | 64,0 % | 94,0 % | 98,0 % | 0,716 | 1 | 77,4 ms |
| Sans diversification (`--max-per-media 0`, expansion activée) | 84,0 % | 94,0 % | 96,0 % | 0,842 | 2 | 117,7 ms |
| Sans agrégation temporelle (`--temporal-agg none`) | 84,0 % | 98,0 % | 100,0 % | 0,871 | 0 | 77,2 ms |
| **Configuration retenue** (expansion, contexte, 1/média, temporel) | **88,0 %** | **100,0 %** | **100,0 %** | **0,899** | **0** | **76,5 ms** |

- **Expansion locale FR→EN** : un lexique générique (transports, ville, personnes,
  actions, couleurs, nature) produit une variante anglaise ; les embeddings des deux
  textes sont mélangés (poids 0,7 pour l'anglais, 0,3 pour l'original) puis
  L2-normalisés. Aucun appel réseau, aucune clé. Gain `dev` : +20 pts R@1, +0,155 mAP,
  sans surcoût de latence mesurable.
- **Diversification** : `max_per_media=1` par défaut garde le meilleur extrait par
  média, ce qui évite qu'une même vidéo occupe tout le top 10. Gain `dev` : +4 pts R@5,
  et 2 requêtes sans hit@10 en moins, +0,029 mAP et −36 % de latence de recherche.
- **Agrégation temporelle** : les scores bruts des segments vidéo sont lissés par une
  gaussienne centrée sur chaque instant (±2 s, σ = 1 s) avant fusion et classement ;
  les images fixes ne sont pas concernées. Gain `dev` : +4 pts R@1, +2 pts R@5,
  +0,028 mAP, sans requête sans hit@10, pour ~1 ms de recherche en plus. Désactivable
  par `--temporal-agg none`.
- **Fusion contexte 0,6/0,4** : conservée telle quelle (réglée sur le `dev` v1), pour
  ne pas multiplier les degrés de liberté sur le `dev` v2.
- **Vecteurs `int8` + vignettes compactes** : vecteurs normalisés quantifiés sur
  `[-127, 127]` (`VECTOR_SCALE=127`), frames en JPEG 192 px q55, crops 240 px q62.
  Sur 48 crops réels, le cosinus fp32 ↔ int8 déquantifié est de **0,9980** en moyenne
  (min 0,9979). Index complet : **71,37 Mo** (14,67 Mo base + 56,70 Mo vignettes),
  dont part vidéo ~56,4 Mo pour 2,085 h → **~27 Mo/h** ; l'ensemble corpus + vidéo
  représente 34,2 Mo/h (cible ≤ 50 Mo/h atteinte, contre ~71 Mo/h estimé en v1).

### Performance et robustesse

| Critère | Cible | Mesure v2 | Statut |
|---|---|---|---|
| Indexation | ≤ 5 min / h de vidéo | **459,6 s** pour 503 images + 2,085 h de vidéo, soit **3,7 min/h** (ffmpeg/CUDA, repli OpenCV) | ✅ |
| Latence requête | ≤ 1 s | **87 ms** médian (p95 92 ms, `dev` temporel) à chaud, embedding compris ; ~0,4–0,7 s à la première requête après démarrage (warm-up CUDA) | ✅ |
| Pic VRAM | ≤ 3,5 Go | **0,78 Go** alloué / 0,80 Go réservé (pic requête, fp16) | ✅ |
| Taille d'index | ≤ 50 Mo / h de vidéo | 71,37 Mo au total ; part vidéo ≈ **27 Mo/h** | ✅ |
| Démarrage à froid | — | ~6,9 s (imports + chargement SigLIP 2) | information |
| Déterminisme | même ordre | tri `(-score, seg_id)`, testé | ✅ |
| Robustesse | 20 entrées variées | 16 images + 4 vidéos synthétiques, 0 erreur | ✅ |
| Tests / CI | verts, sans GPU | **85 tests** pytest + job frontend (Node 22, `npm ci`, build vérifié) | ✅ |
| 100 % local | aucune requête réseau | serveur/CLI sans appel externe ; 0 requête externe au navigateur (Playwright) | ✅ |

## Architecture

```
corpus/ (503 images + 78 vidéos, créditées, SHA-256) ──► findme.cli index
      │
      ├─ Faster R-CNN MobileNetV3 320 ──► détections COCO (images + frames vidéo)
      ├─ tracker IoU maison ────────────► pistes vidéo ≤ 30 s, 1 img/s + cuts ffmpeg
      └─ SigLIP 2 ViT-B/16-256 (fp16) ──► embeddings objet + frame (2 espaces)
                                                     │
                       index/ SQLite (schéma v3) + vecteurs int8 + vignettes 192/240 px
                                                     │
requête FR/EN ─► expansion locale FR→EN ─► SigLIP 2 ─► fusion contexte ─► diversif.
                                                     ├─► CLI (search --json)
                                                     └─► serveur HTTP local ─► React/Vite (webui/)
```

- `findme/index.py` : SQLite (médias, segments, vecteurs int8, méta), indexation
  incrémentale/atomique, décodage ffmpeg (CUDA si possible, repli OpenCV), recherche
  filtrée, fusion (`max`/`weighted`/`context`/`rrf`/`zscore`), **agrégation temporelle
  gaussienne des scores vidéo** (noyaux précalculés et mis en cache), dédoublonnage,
  diversification `max_per_media`.
- `findme/confidence.py` : indice de confiance doux `normal`/`low`/`none`
  (`LOW_CONFIDENCE_SCORE=0.125`, score arrondi à 3 décimales avant comparaison),
  exposé par `/api/search`, `search --json` et l'avertissement texte du CLI.
- `findme/query.py` : normalisation française, lexique local d'expansion FR→EN,
  embedding de requête avec mélange pondéré.
- `findme/detect.py`, `findme/embed.py`, `findme/tracking.py` : détecteur, SigLIP 2,
  suiveur IoU.
- `findme/bench.py` : validation des requêtes, correspondance ±2 s, mAP@10
  multi-cibles, doublons, rappel vidéo, négatives, IC bootstrap, rapports JSON.
- `findme/web.py` + `findme/webui/` : serveur local (Range/HEAD/streaming, `/api/search`,
  `/api/stats`, `/api/frame/<seg_id>`, `/crop/<seg_id>`, `/media/<id>`, CSP, verrou
  inférence/SQLite) et bundle React compilé.
- `benchmark/v2/` : `queries.json`, `SEALED.json`, `corpus_manifest.json`, `results/`
  (`dev-temporal.json`, `dev-no-temporal.json`, `dev.json`, `dev-noexpand.json`,
  `dev-all-segments.json`, `test.json`).
- `frontend/` : sources React 19 + Vite 7 + TypeScript, polices WOFF2 + licences OFL.
- `scripts/` : `demo.sh`, `fetch_corpus.py`, `make_credits.py`, `bench_clip.py`,
  `ui_audit.py` (audit Playwright visuel/accessibilité, 23 contrôles),
  `capture_screenshots.py` (captures 01–09), `make_storyboard.py` (9 planches 16:9).
- `tests/` : 85 tests pytest (sans GPU ni poids).

## Tests et CI

```bash
./.venv/bin/python -m pytest -q   # 85 tests, ~16 s
```

Les tests utilisent un faux embedder/détecteur et des vidéos synthétiques : aucun GPU
ni téléchargement de poids requis. Ils couvrent schéma/migration, vecteurs int8,
indexation atomique et incrémentale, décodage ffmpeg + repli OpenCV, fusion et
diversification, agrégation temporelle gaussienne et son ablation, indice de confiance
doux et bloc `confidence` de l'API, cache de `/api/stats`, expansion de requêtes (y
compris articles anglais), harnais de bench et intégrité scellée v2, en-têtes/CSP,
Range/HEAD, `/api/frame`, traversée de fichiers, polices auto-hébergées et 20 entrées
variées.

`.github/workflows/ci.yml` lance deux jobs : `test` (Python 3.12, PyTorch CPU, pytest,
`--version`/`--help` CLI) et `frontend` (Node 22, `npm ci`, `npm run build`, vérifie que
`findme/webui/` n'a pas divergé des sources). Aucun GPU ni corpus n'est requis en CI.

## Limites connues et écarts assumés

- **Généralisation `test`** : R@1 64 % / R@5 92 % / mAP 0,691 sur le rapport scellé
  (évalué avant l'agrégation temporelle), contre 88 % / 100 % / 0,899 sur `dev` avec
  agrégation temporelle (84 % / 98 % / 0,871 sans). Le split `test` n'a pas été
  relancé : l'écart réel après agrégation n'est pas mesuré. Deux requêtes `test` ne
  trouvent aucune cible dans le top 10 ; les scènes génériques et requêtes complexes
  restent fragiles.
- **Négatives** : pas de rejet binaire → 100 % de faux positifs@10 sur les 4 négatives
  `dev`, même si les scores maximaux sont bas (0,119–0,144). L'indice doux à 0,125 en
  signale 3/4, au prix de 5/50 positives (10 %) signalées à tort (dont 4 trouvées au
  rang 1) ; sa calibration sur `test` n'a pas été mesurée. Un seuil/marge plus fin est
  une piste v3.
- **Détecteur open-vocab** : non retenu à ce stade. Faster R-CNN MobileNetV3 320 est
  conservé (COCO, 20 détections/frame). L'étude séparée d'un détecteur open-vocab
  (OWLv2/OWL-ViT) sur `dev` a été bloquée par le téléchargement des poids
  (~600 Mo) dans l'environnement de mesure ; de plus, une détection par requête sur
  14 716 segments ne peut pas tenir la latence ≤ 1 s, et un pré-index à vocabulaire
  figé perd l'intérêt de l'open-vocab. Décision et plan de mesure : D-011.
- **Agrégation temporelle** : lissage gaussien avant fusion ; elle améliore `dev`
  mais n'a pas été validée sur le `test` scellé (non relancé) et ne modélise pas le
  mouvement à l'intérieur d'un segment. Pas de ré-ranker local ni de modèle vidéo
  dédié.
- **Corpus** : 2 h 05 de vidéo (au lieu de 3–5 h) et 503 images, 1,3 Go ; les métriques
  restent à confirmer sur un corpus plus large. Le split `test` a été évalué une seule
  fois, après gel du moteur.
- **Pas de RAG, pas de génération, pas d'OCR, pas d'audio, pas de VLM, pas de SAM 3,
  pas de reconnaissance faciale ni de ReID** (décisions verrouillées D-001 à D-011).
- **Démarrage à froid** : ~6,9 s pour charger le modèle ; première requête ~0,4–0,7 s
  (chargement des vecteurs et warm-up CUDA), puis ~87 ms médian.

## Cadre éthique et licences

- **Usage autorisé** : archives personnelles, médias, rushes, bibliothèques d'images,
  corpus de démonstration libres. **Interdit** : surveillance des personnes, biométrie,
  identification faciale, ReID, infractions, contenus illégaux ou sans droits.
- Find-me ne détecte que des catégories d'objets génériques (COCO) et des attributs
  visuels ; il ne stocke ni ne compare d'identité de personne.
- Aucun envoi de données à un tiers : tout reste sur la machine locale.
- Code sous licence [MIT](LICENSE). Corpus : 581 fichiers Wikimedia Commons sous
  licences CC BY, CC BY-SA, CC0, domaine public ou FAL — crédits complets, pages
  sources et licences dans [`docs/CREDITS.md`](docs/CREDITS.md) et
  [`docs/CREDITS.json`](docs/CREDITS.json). Polices sous SIL OFL 1.1
  ([`docs/FONTS.md`](docs/FONTS.md)). Les poids SigLIP 2 (Apache-2.0) et Faster R-CNN
  (BSD-3) restent soumis à leurs licences respectives.

## Documentation

- [`DESIGN.md`](DESIGN.md) — direction artistique et design system « salle de
  projection » : tokens, typographies, composants, états, accessibilité, responsive.
- [`TECHNICAL.md`](TECHNICAL.md) — protocole, mesures, ablations, analyse d'erreurs,
  écarts par rapport aux cibles.
- [`docs/VIDEO-SCENARIO.md`](docs/VIDEO-SCENARIO.md) — scénario vidéo de 90 s,
  storyboard 16:9 (`docs/storyboard/`), voix off, tournage et variantes 30 s / 9:16.
- [`docs/DECISIONS.md`](docs/DECISIONS.md) — décisions D-001 à D-013 et sources.
- [`docs/ROADMAP-V2.md`](docs/ROADMAP-V2.md) — feuille de route v2 et statut de
  réalisation.
- [`docs/CREDITS.md`](docs/CREDITS.md) — crédits et licences des 581 médias.
- [`docs/FONTS.md`](docs/FONTS.md) — polices auto-hébergées et licences.
- [`SPEC.md`](SPEC.md) — contrat initial et critères d'acceptation.
- `benchmark/v2/results/` — rapports JSON détaillés par requête et par configuration ;
  `benchmark/results/` — historique v1 (SigLIP 2, CLIP, avant/après).
