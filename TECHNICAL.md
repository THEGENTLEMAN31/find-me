# Documentation technique — Find-me

Ce document décrit le protocole d'évaluation, les mesures obtenues, les comparaisons
avant/après et les écarts assumés par rapport à [`SPEC.md`](SPEC.md). Les décisions
structurantes et leurs sources sont dans [`docs/DECISIONS.md`](docs/DECISIONS.md).

## 1. Environnement de mesure

- Machine : RTX 3050 Laptop (4 Go VRAM), 38 Go RAM, Linux.
- Logiciels : Python 3.14 dans le venv du dépôt, PyTorch 2.14.0+cu130, torchvision 0.29,
  transformers 5.27, OpenCV 5.0, ffmpeg 9.1 (décodage CUDA disponible), pytest 9.2.
- Modèles :
  - embedding texte ↔ image : `google/siglip2-base-patch16-256`, fp16 sur GPU / fp32 sur
    CPU, `torch.inference_mode()`, vecteurs L2-normalisés (dimension 768) ;
  - détection : Faster R-CNN MobileNetV3 Large 320 FPN (torchvision, poids BSD-3),
    seuil 0,45, 20 détections max par frame ;
  - suivi : tracker IoU maison, seuil 0,3, trou max 2,6 s, découpe 30 s, filtrage
    `hits >= 2` ou score ≥ 0,90.

## 2. Corpus et jeu de requêtes

### 2.1 Corpus

- Source : Wikimedia Commons, téléchargé par `scripts/fetch_corpus.py` et crédité dans
  [`docs/CREDITS.md`](docs/CREDITS.md). Le manifeste exact est versionné dans
  `benchmark/corpus_manifest.json` (174 entrées : 160 images, 14 vidéos, 712,6 s de
  vidéo au total).
- Deux paires de fichiers sont identiques au SHA-1 près (`De-Haushund.jpg` /
  `1 minute at the alexa mall in berlin.jpg`, et `ABKC REGISTRATION FOLDER.jpg` /
  `ABCK Registration Binder.jpg`) : l'indexation dédoublonne par SHA-1 et ne garde que
  172 médias (158 images + 14 vidéos).
- Variété : images verticales/paysage, sombres, sans personne, gravures, portraits,
  voitures, chiens, rues, foules ; vidéos 426×240 à 608×1080, 24 à 60 i/s, avec ou sans
  audio, plans fixes ou mouvement de caméra.
- **Écart SPEC** : la cible de 2–5 h de vidéos et ~500 images n'est pas atteinte
  (11,9 min de vidéo, 158 images indexées). Le corpus a été dimensionné pour une
  démonstration publique rapide et pour rester intégralement créditable ; la
  reproductibilité exacte est assurée par le manifeste versionné.

### 2.2 Requêtes annotées (protocole D-004)

- 40 requêtes uniques en français (quelques variantes anglaises dans le texte), soit
  **20 `dev`** et **20 `test`**, sans doublon ni quasi-doublon entre splits (validation
  automatique dans `findme/bench.py`).
- Annotation :
  - pour les images, cibles exhaustives (toutes les images du corpus correspondant à la
    requête, vérifiées visuellement) ;
  - pour les vidéos, intervalles `(média, t0, t1)` vérifiés sur planches contact toutes
    les 2–4 s (`out/contact/`, non versionnées) ; les cibles vidéo sont des passages
    précis, pas seulement le média entier.
- **Hit** : un résultat correspond à une cible si le média est le bon et si son intervalle
  `[t_start, t_end]` recoupe `[t0 − 2 s, t1 + 2 s]` (pour une image, n'importe quel
  segment du média).
- Métriques :
  - `R@k` : part de requêtes avec au moins un hit dans le top k ;
  - `mAP@10` : moyenne des AP par requête, cible multi-cibles comptée une seule fois,
    dénominateur `min(nb_cibles, 10)` ;
  - `doublons@10` : part de résultats du top 10 partageant le média et un intervalle
    chevauchant/à ≤ 2 s d'un résultat mieux classé ;
  - erreur temporelle : `|t_best − borne cible la plus proche|` (0 si dans
    l'intervalle), médiane sur les hits vidéo ;
  - latences mesurées requête par requête (embedding texte puis recherche), à chaud.
- Le split `dev` sert à régler les poids/seuils ; `test` n'est utilisé qu'en fin de cycle
  et reporté tel quel. Le jeu n'a pas été modifié après sa création (`50ba7b8`).

## 3. Pipeline d'indexation

1. **Parcours mixte** du dossier, extensions images (`jpg/jpeg/png/webp/bmp`) et vidéos
   (`mp4/mov/mkv/webm/avi`), détection des doublons SHA-1 et des fichiers modifiés.
2. **Images** : une frame entière (`kind='frame'`, label `scene`, sans timestamp) et un
   segment par détection (`kind='object'`, crop avec marge 8 %, boîte normalisée),
   chacun lié à la frame parente (`frame_seg_id`).
3. **Vidéos** : échantillonnage 1 image/s + changements de plan :
   - décodage ffmpeg (`-hwaccel cuda` si disponible, sinon CPU), filtre
     `select='eq(mod(n,step),0)+gt(scene,0.3)*gte(t-prev_selected_t,0.35)'`, sortie MJPEG
     en pipe ;
   - repli OpenCV si ffmpeg est absent ou échoue (détection de cut par différence
     moyenne sur miniature 64×36, seuil 34) ;
   - tracker IoU global glouton, même label uniquement ; un changement de plan clôt les
     pistes ; une piste conserve le meilleur crop (score × aire) et son instant
     `t_best` ; les pistes `< 2` détections ne sont gardées que si score ≥ 0,90.
4. **Embeddings** : SigLIP 2 encode les crops et les frames ; deux espaces réels
   `object` et `frame` (clé primaire composite `(seg_id, space)`), vecteurs stockés en
   fp16 dans SQLite, normalisés L2 au chargement.
5. **Atomicité/incrémentalité** : un média est écrit en transaction ; en cas d'erreur,
   rollback + suppression des vignettes ; un média inchangé (même SHA-1) est ignoré ;
   un média modifié au même chemin est remplacé. Les métadonnées `schema_version=2`,
   `embedding_model`, `embedding_dim`, `corpus_root` sont stockées dans `meta` et un
   index incompatible est refusé avec un message explicite.

### 3.1 Recherche, fusion et dédoublonnage

Pour une requête texte, calcul des cosinus par espace (`object`, `frame`) puis fusion
configurable :

- `max` : meilleur cosinus brut ;
- `weighted` : `w_espace * cos` (poids par défaut 0,6 / 0,4) ;
- `context` (défaut) : objet = `0,6 * cos_objet + 0,4 * cos_frame_parente` (frame du
  meilleur crop), frame = `1,0 * cos_frame` ; poids réglés sur `dev` uniquement ;
- `rrf` : Reciprocal Rank Fusion (`k=60`, pondérée par espace) ;
- `zscore` : z-score par espace puis poids.

Le classement est déterministe (`-score`, puis `seg_id`). Le dédoublonnage garde au plus
une occurrence par image et fusionne les résultats vidéo d'un même média dont les
intervalles sont à ≤ 2 s ; les filtres (`media`, `space`, `label`, `tri`) sont appliqués
avant le top-k et le total est calculé après dédoublonnage.

## 4. Résultats mesurés

### 4.1 Grille de fusion sur `dev` (réglage uniquement)

| Configuration | `dev` R@1 / R@5 / mAP / doublons / latence médiane | `test` R@1 / R@5 / mAP / doublons / latence médiane |
|---|---|---|
| `object-only` (`max`) | 40,0 / 80,0 / 0,487 / 0 % / 18,9 ms | 55,0 / 85,0 / 0,563 / 0 % / 18,3 ms |
| `frame-only` (`max`) | 85,0 / 95,0 / 0,750 / 0 % / 16,4 ms | 80,0 / 90,0 / 0,701 / 0 % / 16,5 ms |
| `both-max-nodedup` | 65,0 / 95,0 / 0,640 / 48 % / 22,3 ms | 70,0 / 95,0 / 0,640 / 42 % / 22,5 ms |
| `both-max` | 65,0 / 95,0 / 0,719 / 0 % / 24,3 ms | 70,0 / 95,0 / 0,664 / 0 % / 24,5 ms |
| `weighted-0.6-0.4` | 45,0 / 90,0 / 0,577 / 0 % / 24,1 ms | 55,0 / 90,0 / 0,588 / 0 % / 24,3 ms |
| **`context-0.6-0.4` (défaut)** | **90,0 / 95,0 / 0,825 / 0 % / 26,2 ms** | **80,0 / 95,0 / 0,707 / 0 % / 25,9 ms** |
| `rrf` | 60,0 / 95,0 / 0,648 / 0 % / 27,5 ms | 70,0 / 95,0 / 0,652 / 0 % / 28,0 ms |
| `zscore` | 60,0 / 95,0 / 0,691 / 0 % / 24,0 ms | 65,0 / 90,0 / 0,646 / 0 % / 23,9 ms |

Sur l'index v2 pré-optimisation (décodage OpenCV), les poids testés sur `dev` pour
`context` étaient : 0,8/0,2 (R@1 80, R@5 95, mAP 0,809), 0,7/0,3 (85 / 95 / 0,823),
0,65/0,35 (90 / 95 / 0,831), **0,6/0,4 (90 / 95 / 0,837)**. Le poids 0,6/0,4 a été
retenu avant l'évaluation test ; le tableau ci-dessus donne les valeurs de l'index final
(décodage ffmpeg, segments quasi identiques).

Observations : la frame entière est une baseline forte (bonne pour les scènes), les
crops seuls perdent le contexte et les attributs (« robe rouge » sans décor), la fusion
`max` sans dédoublonnage explose à 42–48 % de doublons (nombreuses pistes/crops du même
média). La fusion contexte apporte le meilleur compromis qualité/latence et le
dédoublonnage ramène les doublons à 0 %.

### 4.2 Baseline CLIP ViT-B/32 vs SigLIP 2

CLIP (`openai/clip-vit-base-patch32`) est ré-encodé sur les vignettes des **mêmes
segments** (script `scripts/bench_clip.py`, rapport `benchmark/results/clip-vit-b32.json`).
CLIP étant entraîné en anglais, les requêtes françaises sont évaluées telles quelles et
via les traductions de `benchmark/queries_en.json` (traductions manuelles, sans réglage
sur les résultats) :

| Modèle / configuration | Split | Requêtes | R@1 | R@5 | mAP@10 |
|---|---|---|---:|---:|---:|
| CLIP `frame-only` | `dev` | FR | 65,0 % | 90,0 % | 0,628 |
| CLIP `frame-only` | `dev` | EN | 75,0 % | 95,0 % | 0,754 |
| CLIP `frame-only` | `test` | FR | 65,0 % | 70,0 % | 0,574 |
| CLIP `frame-only` | `test` | EN | 75,0 % | 80,0 % | 0,652 |
| CLIP `context-0,6/0,4` | `test` | FR | 65,0 % | 70,0 % | 0,574 |
| CLIP `context-0,6/0,4` | `test` | EN | 80,0 % | 85,0 % | 0,703 |
| **SigLIP 2 `context-0,6/0,4`** | `test` | FR (natif) | **80,0 %** | **95,0 %** | **0,707** |

Conclusion : à qualité d'image identique, SigLIP 2 conserve l'avantage sur CLIP en
retrieval naturel, surtout en R@5 (95 % vs 85 % même avec traduction anglaise) et sans
étape de traduction. La comparaison CLIP est une baseline, pas le moteur livré.

### 4.3 Avant / après le cycle d'amélioration

**Index v0 (commit `0972da0`)** : 165 médias (158 images + 7 vidéos), 1 212 vecteurs tous
dans l'espace `object` (les frames vidéo étaient mélangées aux crops), pas de fusion ni
de dédoublonnage, 30 requêtes d'origine (dont un doublon exact et des cibles
incomplètes). Pour comparer honnêtement, l'ancien index a été conservé dans
`/tmp/opencode/baseline/index-v0` et réévalué avec le protocole actuel ; les 7 vidéos
ajoutées depuis n'existent pas dans v0, d'où deux mesures : toutes les requêtes
possibles (« ALL ») et le sous-ensemble commun dont toutes les cibles sont présentes
(14 requêtes par split, rapport `benchmark/results/before-v0.json`).

| Étape | Split | Requêtes | R@1 | R@5 | mAP@10 | Doublons@10 |
|---|---|---|---:|---:|---:|---:|
| Index v0, recherche sans dédoublonnage | `dev` | 20 (14 communes) | 50,0 % (71,4 %) | 70,0 % (100 %) | 0,400 (0,571) | 47,0 % (52,9 %) |
| Index v2 final, contexte 0,6/0,4 | `dev` | 20 | **90,0 %** | **95,0 %** | **0,825** | **0,0 %** |
| Index v0, recherche sans dédoublonnage | `test` | 20 (14 communes) | 65,0 % (85,7 %) | 70,0 % (92,9 %) | 0,556 (0,759) | 45,5 % (50,0 %) |
| Index v2 final, contexte 0,6/0,4 | `test` | 20 | **80,0 %** | **95,0 %** | **0,707** | **0,0 %** |

Les gains viennent de la séparation réelle des espaces (`object`/`frame`), du suivi
vidéo et des crops, de la fusion contexte et du dédoublonnage ; le jeu de requêtes a
aussi été corrigé (cibles exhaustives, libellés, timestamps vidéo, suppression du
doublon de la requête 30).

**Optimisation du décodage vidéo (D-006).** L'index v2 initial décodait toutes les
frames avec OpenCV et les redimensionnait en Python (241,6 s pour le corpus, ~20 min/h).
Le décodeur ffmpeg/CUDA par sélection (`eq(mod(n,step),0)+gt(scene,0.3)*…`) produit des
segments quasi identiques (2 429 segments ; un écart d'une frame sur deux vidéos longues)
en **56,3 s**, soit **4,7 min/h**. Le split test a été réévalué après ce changement
(légère variation de l'index) ; résultats avant/après optimisation :

| Index | `dev` R@1 / R@5 / mAP | `test` R@1 / R@5 / mAP |
|---|---|---|
| v2 avant optimisation (OpenCV) | 90,0 / 95,0 / 0,837 | 85,0 / 95,0 / 0,712 |
| **v2 final (ffmpeg/CUDA)** | **90,0 / 95,0 / 0,825** | **80,0 / 95,0 / 0,707** |

Les deux versions respectent les cibles qualité ; les chiffres publiés partout
(README, rapports JSON) sont ceux de l'index final. Le test ayant été regardé une
première fois avant l'optimisation de performance, le second passage est signalé comme
une limite de protocole : aucune modification de requête, de poids ou de seuil n'a été
faite entre les deux, seulement le décodage vidéo.

### 4.4 Analyse d'erreurs (`test`)

7 requêtes test sont sous 0,6 d'AP :

| id | Requête | Rang du 1er hit | Rappel@10 | AP | Diagnostic |
|---:|---|---:|---:|---:|---|
| 21 | un chien noir | 1 | 0,43 | 0,31 | 3 chiens noirs sur 7 trouvés ; confusion avec d'autres chiens et images de frame |
| 22 | des personnes déguisées pour une parade | 5 | 1,0 | 0,20 | bonne cible mais noyée sous des crops de personnes génériques |
| 29 | des collines verdoyantes | 2 | 1,0 | 0,50 | cible unique retrouvée en 2e position |
| 30 | une rue de ville avec des voitures | 1 | 0,33 | 0,33 | 1 cible sur 3 ; les rues vidéo privilégient des instants hors cible |
| 38 | des bus et des voitures à un carrefour | 1 | 0,50 | 0,50 | 1 vidéo sur 2 ; confusion entre carrefours filmés |
| 39 | un taxi dans une rue animée | 2 | 1,0 | 0,39 | cible trouvée mais derrière un véhicule d'urgence |
| 40 | des personnes qui attendent sur un trottoir | absent | 0,0 | 0,00 | **seul échec R@10** : scène générique, cible temporelle 78–112 s |

Les forces sont les requêtes d'objet/attribut (« robe rouge », « chien », « voiture ») ;
les faiblesses sont les scènes génériques et les longs intervalles vidéo où le meilleur
instant n'est pas nécessairement l'instant attendu. Aucune règle spéciale par requête
n'est utilisée.

## 5. Performance, taille et robustesse

Mesures sur l'index final (RTX 3050 Laptop, 172 médias : 158 images + 14 vidéos,
712,6 s de vidéo, 2 429 segments) :

| Métrique | Cible SPEC | Mesure | Statut |
|---|---|---|---|
| Temps d'indexation | ≤ 5 min / h de vidéo | **56,3 s** pour 11,9 min de vidéo + 158 images → **4,7 min/h** | ✅ |
| Pic VRAM | ≤ 3,5 Go | **0,94 Go** alloué, 1,04 Go réservé | ✅ |
| Latence requête top 10/20 | ≤ 1 s | **25,9 ms** médian (embedding + recherche), p95 28,4 ms ; top 20 mesuré 30–39 ms à chaud | ✅ |
| Démarrage CLI à froid | — | ~10,6 s (imports Python + chargement du modèle) hors mesure de latence de requête | information |
| Taille d'index | ≤ 50 Mo / h de vidéo | 23,45 Mo pour le corpus mixte ; part vidéo extrapolée ≈ **71 Mo/h** (10,37 Mo de vignettes vidéo + part DB) | ❌ écart |
| Incrémentalité | ne pas réindexer | 2 fichiers identiques ignorés, média modifié remplacé ; testé | ✅ |
| Requêtes vides / sans résultat / accents / majuscules | réponse propre | validations HTTP 400, filtres sans résultat, embedder insensible à la casse/accents, testés | ✅ |
| Déterminisme | ordre identique | tri `(-score, seg_id)`, testé | ✅ |
| 20 entrées variées | 20/20 sans crash | test synthétique 16 images (formats/tailles/sombre/vertical) + 4 vidéos muettes, 0 erreur | ✅ |
| 100 % local | aucune requête réseau | serveur/CLI sans appel externe ; CSP `self`, 0 requête externe vérifiée dans le navigateur | ✅ |

### 5.1 Écart taille d'index

Le corpus contient 1 591 segments vidéo (721 frames + 870 objets) et 838 segments image.
Les vignettes vidéo pèsent 10,37 Mo (frames 6,75 Mo, objets 3,62 Mo) et la part vidéo de
la base SQLite (5,5 Mo au total) est d'environ 3,6 Mo, soit ~14 Mo pour 712,6 s → ~71 Mo
par heure de vidéo. La cible de 50 Mo/h n'est donc pas tenue (~1,4×). Pistes non
appliquées pour ne pas rouvrir le protocole d'évaluation : vecteurs int8 (~2 Mo/h gagnés),
vignettes de frame en 192 px/q65, `PRAGMA page_size`/VACUUM. La qualité resterait à
re-mesurer après toute compression.

### 5.2 Robustesse et tests

- **71 tests pytest** verts en ~15 s sans GPU ni téléchargement de poids :
  - `tests/test_tracking.py` : IoU, association même label, trous temporels, cuts,
    découpe 30 s, meilleur crop, appariement glouton global ;
  - `tests/test_index.py` : schéma/migration, méta et refus de modèle incompatible,
    écriture atomique/rollback, doublons SHA-1, incrémental, espaces `object`/`frame`,
    fusion `max`/`weighted`/`context`/`rrf`/`zscore`, dédoublonnage image/vidéo, filtres,
    tri, facettes, décodeur vidéo ffmpeg + repli OpenCV, 20 entrées variées, déterminisme ;
  - `tests/test_bench.py` : validation du jeu, correspondance ± 2 s, erreur temporelle,
    doublons, AP multi-cibles, agrégation, `run_bench` de bout en bout ;
  - `tests/test_web.py` : fichiers statiques, en-têtes de sécurité et CSP, HEAD, `/api/stats`,
  validation `q`/`top`/filtres, Range explicite/ouverte/suffixe, `416`, traversée
  de répertoire bloquée, routes crop/média, `_resolve_corpus`.
- **CI** : `.github/workflows/ci.yml` (ubuntu-latest, Python 3.12, PyTorch CPU, pytest,
  vérification `--version` et `--help` des commandes CLI). Aucun GPU, poids ou corpus
  requis.

## 6. Interface web (D-005)

Le serveur `findme/web.py` (stdlib, `ThreadingHTTPServer`, écoute par défaut
`127.0.0.1:8765`) :

- valide `q` (≤ 300 caractères) et `top` (1..100), les filtres `media`, `space`, `label`,
  `sort` ; renvoie `400` avec un message JSON clair ;
- expose `/`, `/style.css`, `/app.js`, `/api/stats` (statistiques + facettes de labels),
  `/api/search`, `/crop/<seg_id>`, `/media/<media_id>` ;
- gère `HEAD`, `Range` (bornes, ouvertes, suffixe `bytes=-N`), `206`, `416`, streaming par
  blocs et `Cache-Control` adapté ;
- protège l'accès aux médias (résolution sous `corpus_root`, refus `403` hors racine),
  applique CSP `default-src 'self'`, `nosniff`, `no-referrer`, `DENY` ;
- sérialise inférence et accès SQLite par un verrou `RLock`, stocke `corpus_root` dans
  `meta` pour retrouver les médias après déplacement du dépôt.

Le front (`findme/webui/`) est volontairement sans dépendance ni CDN : recherche
accessible (`role=search`, labels), états chargement/erreur/vide, filtres et facettes,
URL/historique (`pushState`/`popstate`), `AbortController` contre les réponses obsolètes,
modale avec focus trap, `inert`, restauration du focus, navigation clavier, lecteur
vidéo sans autoplay sonore, seek sur `t_best`, lecture bornée/boucle, fallback format,
copie de lien/timestamp/chemin. Voir captures dans `docs/screenshots/` et détail dans
`DECISIONS.md` (D-005).

## 7. Limites et écarts par rapport à `SPEC.md`

| Point SPEC | État | Justification / suite |
|---|---|---|
| Corpus 2–5 h vidéo + ~500 images | 11,9 min + 158 images | Contrainte de temps et de crédits ; reproductibilité assurée par `benchmark/corpus_manifest.json` ; métriques à reconfirmer sur corpus élargi |
| Taille index ≤ 50 Mo/h vidéo | ~71 Mo/h estimé | Écart documenté §5.1 ; aucune compression destructive appliquée avant de figer le benchmark |
| Latence ≤ 1 s | 25,9 ms à chaud, ~10,6 s CLI à froid | Le serveur web charge le modèle une fois ; le chargement à froid CLI est hors requête mais signalé |
| Indexation ≤ 5 min/h | 4,7 min/h | Atteint grâce au décodage ffmpeg/CUDA ; dépend de ffmpeg et d'un GPU CUDA, repli OpenCV plus lent (~20 min/h) |
| Test évalué une seule fois | Deux passages | Optimisation de performance après le premier passage, sans changement de requêtes/poids/seuils ; signalé §4.3 |
| 20 entrées variées | 20/20 en test synthétique | Pas de jeu de 20 fichiers réels séparé ; les 172 médias du corpus couvrent déjà formats/orientations/sans personne |
| 100 % local | Oui à l'exécution | Premier téléchargement des poids si cache vide = étape d'installation ; aucune requête au serveur/CLI en fonctionnement |
| Pas de reconnaissance faciale / ReID / VLM / SAM | Respecté | Décisions verrouillées D-001 à D-006 ; détection COCO générique uniquement |
| Licence code MIT | Oui | `LICENSE` ; médias sous licences Wikimedia créditées dans `docs/CREDITS.md` |

## 8. Reproductibilité

```bash
./scripts/demo.sh                                      # tout en une commande
./.venv/bin/python scripts/fetch_corpus.py --manifest benchmark/corpus_manifest.json
./.venv/bin/python -m findme.cli index corpus --reset
./.venv/bin/python -m findme.cli bench --split test --summary
./.venv/bin/python -m findme.cli bench --split dev --summary
./.venv/bin/python scripts/bench_clip.py                # baseline CLIP (télécharge CLIP au besoin)
./.venv/bin/python -m pytest -q
```

Rapports JSON versionnés :

- `benchmark/results/siglip2-context-dev.json` et `…-test.json` : rapports détaillés par
  requête du système livré ;
- `benchmark/results/baselines.json` : grille complète des fusions SigLIP 2 ;
- `benchmark/results/clip-vit-b32.json` : baseline CLIP FR/EN ;
- `benchmark/results/before-v0.json` : mesure AVANT sur l'index v0.
