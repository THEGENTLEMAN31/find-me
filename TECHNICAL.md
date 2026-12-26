# Documentation technique — Find-me v2

Ce document décrit le protocole d'évaluation v2, les mesures obtenues, les ablations
et les écarts assumés par rapport à [`SPEC.md`](SPEC.md). Les décisions structurantes
et leurs sources sont dans [`docs/DECISIONS.md`](docs/DECISIONS.md). Le benchmark v1
(`benchmark/queries.json`, `benchmark/results/`) est conservé comme historique ; ses
chiffres ne servent plus de test final.

## 1. Environnement de mesure

- Machine : RTX 3050 Laptop (4 Go VRAM), 38 Go RAM, Linux.
- Logiciels : Python 3.14 dans le venv du dépôt, PyTorch 2.14.0+cu130, torchvision
  0.29, transformers 5.27, OpenCV 5.0, ffmpeg 9.1 (décodage CUDA disponible), pytest 9.2,
  Node 22.14 (build frontend uniquement).
- Modèles :
  - embedding texte ↔ image : `google/siglip2-base-patch16-256` (375 M paramètres,
    Apache-2.0), fp16 sur GPU / fp32 sur CPU, `torch.inference_mode()`, vecteurs
    L2-normalisés (dimension 768) ;
  - détection : Faster R-CNN MobileNetV3 Large 320 FPN (torchvision, licence BSD-3),
    seuil 0,45, 20 détections max par frame ;
  - suivi : tracker IoU maison, seuil 0,3, trou max 2,6 s, découpe 30 s, filtrage
    `hits >= 2` ou score ≥ 0,90.

## 2. Corpus et benchmark v2

### 2.1 Corpus v2

- Source : Wikimedia Commons, 581 médias listés dans
  `benchmark/v2/corpus_manifest.json` (SHA-256
  `f9990b447bdb08a2b24f69717fa4b7fc8c8baa3687c1d4aa214abfd185a6c26a`), chacun avec
  titre, page, licence, auteur, dimensions, SHA-256 et URL de téléchargement exacte.
  Téléchargement reproductible :
  `scripts/fetch_corpus.py --manifest benchmark/v2/corpus_manifest.json` (vérification
  SHA-256 fichier par fichier).
- **503 images** (120,9 Mo) et **78 vidéos** (1 182,6 Mo), soit **1 303,4 Mo** ;
  **7 505,8 s** de vidéo (~2 h 05), 33 thèmes : transports, rues, marchés, parcs,
  plages, forêts, animaux, événements, météo, etc.
- Diversité : images de 552 à 16 320 px de large, orientations variées, scènes sans
  personne, foules, intérieurs/extérieurs ; vidéos de 20,8 s à 240,1 s, définitions et
  cadences variées (plans fixes ou caméra mobile).
- Crédits complets : [`docs/CREDITS.md`](docs/CREDITS.md) et
  [`docs/CREDITS.json`](docs/CREDITS.json) (générés depuis le manifeste par
  `scripts/make_credits.py`).
- **Écart SPEC** : la cible initiale de 3–5 h de vidéo n'est pas atteinte (2,085 h,
  78 vidéos), mais la cible de ~500 images est tenue (503). Le corpus reste
  intégralement créditable et reproductible par manifeste.

### 2.2 Requêtes annotées (benchmark v2 scellé)

- Fichier `benchmark/v2/queries.json` (SHA-256
  `7a58c81e6193bd91f04329a0e046ed410c81ba1ee468c5155a350d320d5f93ca`), scellé dans
  `benchmark/v2/SEALED.json` avec le hash du manifeste corpus. Un test pytest vérifie
  ces hashes, la structure et le fait que toutes les cibles existent dans le manifeste.
- **100 requêtes positives en français** : 50 `dev` et 50 `test`, réparties en
  5 catégories × 10 requêtes par split : `objet_attribut`, `scene`, `action`,
  `relation`, `complexe`. Aucun doublon ni quasi-doublon entre splits (validation
  automatique dans `findme/bench.py`).
- **8 requêtes négatives séparées** (4 `dev` : #102, #104, #106, #108 ; 4 `test` :
  #101, #103, #105, #107), sans cible dans le corpus, exclues des R@k/mAP et
  évaluées à part pour la calibration.
- **Cibles** : 214 au total (109 `dev`, 105 `test`) sur 189 médias distincts :
  - 182 cibles images exhaustives (`t0=t1=null`) ;
  - 32 cibles vidéo `(media, t0, t1)` vérifiées sur planches contact, avec tolérance
    ±2 s à la correspondance.
- **Hit** : le résultat doit porter sur le même média ; pour une image, n'importe quel
  segment du média convient ; pour une vidéo, l'intervalle `[t_start, t_end]` doit
  recouper `[t0 − 2 s, t1 + 2 s]`.
- **Métriques** :
  - `R@k` : part de requêtes avec au moins un hit dans le top k ;
  - `mAP@10` : moyenne des AP par requête, cible multi-cibles comptée une seule fois,
    dénominateur `min(nb_cibles, 10)` ;
  - `doublons@10` : part de résultats du top 10 partageant le média et un intervalle
    chevauchant / à ≤ 2 s d'un résultat mieux classé ;
  - erreur temporelle : `|t_best − borne cible la plus proche|` (0 si dans
    l'intervalle), médiane sur les hits vidéo ;
  - rappel moyen des cibles vidéo@10 et nombre de requêtes sans hit@10 ;
  - IC 95 % bootstrap (2 000 rééchantillonnages) sur R@k et mAP@10 ;
  - latences par requête : embedding texte, recherche, total (à chaud).
- **Protocole** : `dev` sert à tous les réglages (expansion, diversification, vérification
  de la fusion) ; `test` est gelé et évalué **une seule fois** après gel du moteur
  (rapport `benchmark/v2/results/test.json`). Un correctif ultérieur du lexique
  d'expansion (protection des articles anglais « a » / « the ») a été vérifié comme
  sans effet sur les requêtes françaises du benchmark (aucune occurrence de ces mots
  isolés) ; le rapport `test` n'a pas été relancé.

## 3. Pipeline d'indexation et de recherche

### 3.1 Indexation

1. **Parcours mixte** du dossier, extensions images (`jpg/jpeg/png/webp/bmp`) et vidéos
   (`mp4/mov/mkv/webm/avi`), détection des doublons SHA-1 et des fichiers modifiés.
2. **Images** : une frame entière (`kind='frame'`, label `scene`, sans timestamp) et un
   segment par détection (`kind='object'`, crop avec marge 8 %, boîte normalisée), liés
   à la frame parente (`frame_seg_id`).
3. **Vidéos** : échantillonnage ~1 image/s + changements de plan :
   - décodage ffmpeg (`-hwaccel cuda` si disponible, sinon CPU), filtre
     `select='eq(mod(n,step),0)+gt(scene,0.3)*gte(t-prev_selected_t,0.35)'`, sortie
     MJPEG en pipe ;
   - repli OpenCV si ffmpeg est absent ou échoue (`FINDME_FFMPEG=0` force le repli) ;
   - tracker IoU global glouton, même label uniquement ; un changement de plan clôt les
     pistes ; une piste conserve le meilleur crop (score × aire) et son instant
     `t_best` ; les pistes `< 2` détections ne sont gardées que si score ≥ 0,90.
4. **Embeddings** : SigLIP 2 encode les crops et les frames ; deux espaces réels
   `object` et `frame` (clé primaire composite `(seg_id, space)`).
5. **Stockage compact (schéma 3)** : vecteurs normalisés quantifiés en **int8**
   (`VECTOR_SCALE=127`, 768 octets par vecteur au lieu de 1 536 en fp16), vignettes
   JPEG : frames **192 px max, q55** ; crops **240 px max, q62**. La base stocke
   `schema_version=3`, `embedding_model`, `embedding_dim`, `corpus_root` ; un index
   incompatible est refusé avec un message explicite (`--reset`).
6. **Atomicité/incrémentalité** : un média est écrit en transaction ; en cas d'erreur,
   rollback + suppression des vignettes ; un média inchangé (même SHA-1) est ignoré ;
   un média modifié au même chemin est remplacé.

### 3.2 Recherche

- **Expansion locale FR→EN** (`findme/query.py`) : pliage des accents et élisions,
  lexique générique français → anglais (transports, ville, personnes, actions,
  couleurs, nature, mots grammaticaux), réordonnancement simple des adjectifs. Pour une
  requête française reconnue, `embed_query` calcule les embeddings des deux textes,
  mélange `0,3 * original + 0,7 * variante anglaise`, puis L2-normalise. Désactivable
  par `--no-expand` (options de `search` et `bench`). Aucun appel réseau, aucune clé API, aucune règle par requête de benchmark.
  Les articles anglais isolés (`a`, `the`) sont protégés pour que les requêtes anglaises
  ne soient pas traduites à tort ; les accents français (`à`, `thé`) restent traduits.
- **Fusion** configurable par espace (`object`, `frame`) :
  - `max` : meilleur cosinus brut ;
  - `weighted` : `w_espace * cos` (0,6 / 0,4) ;
  - `context` (défaut) : objet = `0,6 * cos_objet + 0,4 * cos_frame_parente` (frame du
    meilleur crop), frame = `1,0 * cos_frame` ;
  - `rrf` : Reciprocal Rank Fusion (`k=60`, pondérée par espace) ;
  - `zscore` : z-score par espace puis poids.
  Les poids 0,6/0,4 ont été réglés sur le `dev` v1 et conservés tels quels sur v2.
- **Agrégation temporelle** (`findme/index.py`, `findme/config.py`) : avant fusion et
  classement, les scores bruts des segments vidéo sont lissés par une gaussienne
  centrée sur chaque instant de la vidéo (`TEMPORAL_AGG="gauss"`, demi-fenêtre
  `TEMPORAL_WINDOW=2.0 s`, `TEMPORAL_SIGMA=1.0 s`) : `score_lissé(t) = Σ w(t−t_i) ·
  score_i / Σ w(t−t_i)` sur les frames/objets voisins du même média. Les images fixes
  ne sont pas concernées. Les noyaux par média sont précalculés une fois puis mis en
  cache (`_temporal_kernels`); désactivable par `--temporal-agg none` (aucun
  changement de schéma d'index).
- **Dédoublonnage** : au plus une occurrence par image ; fusion des résultats vidéo d'un
  même média dont les intervalles sont à ≤ 2 s (`DEDUP_GAP=2.0`).
- **Diversification** : `DEFAULT_MAX_PER_MEDIA=1` — seul le meilleur extrait d'un média
  est conservé dans le top-k (option CLI `--max-per-media N`, `0` = illimité). Les
  filtres (`media`, `space`, `label`, `tri`) sont appliqués avant le top-k ; le total
  est calculé après dédoublonnage/diversification. Classement déterministe
  `(-score, seg_id)`.
- **Latence** : le cache de vecteurs est chargé au premier appel (`_load_vectors`), puis
  les recherches suivantes sont purement numpy sur 14 716 vecteurs.

## 4. Résultats mesurés — benchmark v2

Rapports JSON versionnés :

| Fichier | Contenu |
|---|---|
| `benchmark/v2/results/dev-temporal.json` | **configuration retenue** sur `dev` : agrégation temporelle gaussienne active (50 positives + 4 négatives, avec indice de confiance) |
| `benchmark/v2/results/dev-no-temporal.json` | ablation `--temporal-agg none` sur `dev` |
| `benchmark/v2/results/dev.json` | configuration antérieure sur `dev` (sans agrégation temporelle ni indice de confiance) |
| `benchmark/v2/results/test.json` | configuration gelée sur `test`, évalué **une seule fois**, avant l'agrégation temporelle |
| `benchmark/v2/results/dev-noexpand.json` | ablation sans expansion FR→EN (`dev`) |
| `benchmark/v2/results/dev-all-segments.json` | ablation sans diversification (`--max-per-media 0`, `dev`) |

### 4.1 Résultats principaux

| Split | R@1 | R@5 | R@10 | mAP@10 | Doublons@10 | Erreur temp. médiane | Sans hit@10 | Rappel vidéo@10 moyen | Latence médiane (p95) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `dev` (50 pos., **temporel**) | **88,0 %** | **100,0 %** | **100,0 %** | **0,899** | 0,0 % | 0,0 s (n=13) | **0** | **1,000** | **87,3 ms (92,2 ms)** |
| `dev` (50 pos., `--temporal-agg none`) | 84,0 % | 98,0 % | 100,0 % | 0,871 | 0,0 % | 0,0 s (n=13) | 0 | 1,000 | 87,9 ms (130,2 ms) |
| `test` (50 pos., **scellé, avant temporel**) | **64,0 %** | **92,0 %** | **96,0 %** | **0,691** | **0,0 %** | **0,0 s** (n=18) | **2** | **0,972** | **86,0 ms** (120,1 ms) |

Intervalles de confiance bootstrap 95 % (2 000 tirages) :

| Split | R@1 | R@5 | R@10 | mAP@10 |
|---|---|---|---|---|
| `dev` (temporel) | [0,780 ; 0,960] | [1,000 ; 1,000] | [1,000 ; 1,000] | [0,843 ; 0,951] |
| `test` (scellé) | [0,500 ; 0,760] | [0,840 ; 0,980] | [0,900 ; 1,000] | [0,589 ; 0,783] |

Les latences totales se décomposent en embedding ~10,8 ms et recherche ~76,5 ms
(médianes `dev` temporel) / ~10,8 ms et ~75,2 ms (`test`). La latence p95 `test` est
plus élevée (120,1 ms) car certaines requêtes chargent plus de résultats / doublons
avant diversification. **Le split `test` n'a pas été réévalué** après l'ajout de
l'agrégation temporelle ou de l'indice de confiance : `test.json` reste le rapport
scellé de la configuration précédente, et l'écart `dev`/`test` ne peut pas être
réinterprété avec le nouveau moteur.

### 4.2 Par catégorie

| Catégorie | n par split | `dev` temporel R@1 / R@5 / mAP@10 | `test` scellé R@1 / R@5 / mAP@10 |
|---|---:|---|---|
| `objet_attribut` | 10 | 100 % / 100 % / 0,993 | 70 % / 90 % / 0,764 |
| `scene` | 10 | 90 % / 100 % / 0,926 | 50 % / 100 % / 0,657 |
| `action` | 10 | 80 % / 100 % / 0,853 | 70 % / 100 % / 0,729 |
| `relation` | 10 | 90 % / 100 % / 0,920 | 70 % / 90 % / 0,684 |
| `complexe` | 10 | 80 % / 100 % / 0,802 | 60 % / 80 % / 0,622 |

Gains de l'agrégation temporelle sur `dev` par rapport à `dev-no-temporal` : R@1 +4 pts
(84 → 88), R@5 +2 pts (98 → 100), mAP@10 +0,028 (0,871 → 0,899), catégorie `complexe`
R@1 70 → 80 % et mAP 0,747 → 0,802, `objet_attribut` 90 → 100 %.

### 4.3 Ablations sur `dev`

| Configuration | R@1 | R@5 | R@10 | mAP@10 | Doublons | Sans hit@10 | Recherche médiane |
|---|---:|---:|---:|---:|---:|---:|---:|
| Sans expansion (`dev-noexpand`) | 64,0 % | 94,0 % | 98,0 % | 0,716 | 0 % | 1 | 77,4 ms |
| Sans diversification (`dev-all-segments`) | 84,0 % | 94,0 % | 96,0 % | 0,842 | 0 % | 2 | 117,7 ms |
| Sans agrégation temporelle (`dev-no-temporal`) | 84,0 % | 98,0 % | 100,0 % | 0,871 | 0 % | 0 | 77,2 ms |
| **Configuration retenue** (`dev-temporal`) | **88,0 %** | **100,0 %** | **100,0 %** | **0,899** | **0 %** | **0** | **76,5 ms** |

- L'expansion apporte +20 pts de R@1 et +0,155 de mAP sur `dev`, sans coût de latence
  mesurable (embedding de 2 textes en un seul batch).
- La diversification `max_per_media=1` apporte +4 pts de R@5, +0,029 de mAP, supprime
  les 2 requêtes sans hit@10 et réduit la recherche de 117,7 ms à 75,4 ms.
- L'agrégation temporelle gaussienne (±2 s, σ = 1 s) apporte +4 pts R@1, +2 pts R@5,
  +0,028 mAP sur `dev`, supprime le dernier point faible sans requête sans hit@10 pour
  ~1 ms de recherche supplémentaire. Le lissage est calculé sur les scores vidéo avant
  fusion ; les images fixes sont inchangées. Ablation : `--temporal-agg none`.
- Effet `int8` : cosinus moyen fp32 ↔ int8 déquantifié **0,9980** (min 0,9979) mesuré
  sur 48 crops réels ; aucun impact perceptible sur les métriques `dev`.

### 4.4 Requêtes négatives (calibration)

| Split | FP@1 | FP@5 | FP@10 | Score max médian | Signalées « confiance faible » |
|---|---:|---:|---:|---:|---:|
| `dev` (n=4, temporel) | 100 % | 100 % | 100 % | 0,122 | **75 %** (3/4 ; 4e à 0,144 = `normal`) |
| `dev` (n=4, sans temporel) | 100 % | 100 % | 100 % | 0,137 | 0 % (aucune sous 0,125) |
| `test` (n=4, scellé) | 100 % | 100 % | 100 % | 0,112 | non mesuré (rapport antérieur) |

Le moteur ne rejette aucune requête : le top-k est toujours renvoyé. **Indice de
confiance doux** (`findme/confidence.py`, `LOW_CONFIDENCE_SCORE=0.125`) : le meilleur
score est arrondi à 3 décimales (précision affichée) puis comparé au seuil ; s'il est
strictement sous 0,125, l'API ajoute
`confidence={"level":"low","top_score":…,"threshold":0.125}` et l'UI affiche une
bannière « Correspondance ténue » sans masquer les résultats (le CLI texte affiche le
même avertissement). Sur `dev` temporel : 3/4 négatives signalées (scores 0,119–0,123),
mais aussi 5/50 positives (10 % : #2, #8, #26 et #70 trouvées au rang 1, #65 au rang 5),
soit une bannière affichée sur 10 % des requêtes positives — même lorsque la cible est
déjà première, car le repère qualifie un score bas et non un échec de recherche.
`summary.low_confidence_rate` (positives) = 0,1 ; `summary.negatives.low_confidence_rate`
= 0,75. Le seuil est un repère indicatif (aucun rejet binaire, aucune calibration sur
`test`), issu de l'observation de la séparation des scores sur `dev` ; piste v3 :
marge de score et seuil dépendant de la requête. Le rapport `test.json` antérieur ne
contient pas cette métrique et n'a pas été relancé.

### 4.5 Analyse d'erreurs

**`test`** : 14 requêtes ont un AP < 0,5, dont 2 sans aucun hit@10 :

| id | Requête | Catégorie | Rang 1er hit | AP | Diagnostic |
|---:|---|---|---:|---:|---|
| 73 | un bus suivi par une voiture noire | relation | — | 0,000 | aucune cible dans le top 10 ; relation spatiale/cooccurrence difficile |
| 91 | des chevaux montés par des cavaliers | complexe | — | 0,000 | aucune cible ; objets petits/multiples |
| 12 | un bus articulé bleu et blanc | objet_attribut | 7 | 0,143 | attributs couleur + type de bus peu discriminants |
| 20 | un tramway orange et blanc | objet_attribut | 3 | 0,333 | cible retrouvée mais noyée sous d'autres véhicules |
| 33 | des immeubles parisiens sous la neige qui tombe | scene | 2 | 0,250 | scène générique, 1 cible sur 2 |
| 34 | un marché couvert avec des étals | scene | 2 | 0,225 | 1 cible sur 2 |
| 35 | une plage balayée par les vagues | scene | 2 | 0,250 | 1 cible sur 2, confusions plage/eau |
| 55 | un cheval brun qui broute dans un pré | action | 2 | 0,302 | 3/4 cibles, action peu marquée |
| 56 | des piétons qui traversent sur un passage piéton | action | 2 | 0,167 | 2/5 cibles |
| 71 | un chat à la fenêtre | relation | 4 | 0,250 | relation spatiale fine |
| 76 | un train qui quitte la gare | relation | 4 | 0,250 | mouvement non capté par un embedding image fixe |
| 80 | un pont qui enjambe une rivière | relation | 1 | 0,344 | 2/3 cibles |
| 94 | une fille qui promène son chien en ville | complexe | 6 | 0,167 | deux objets + action |
| 95 | un étal de fruits et légumes colorés | complexe | 2 | 0,489 | 5/6 cibles mais mauvais classement |

**`dev`** : aucune requête sans hit@10 ; deux requêtes restent sous 0,5 d'AP :
#65 « un homme posant sur un pont de bois dans la forêt » (AP 0,167 sur `dev.json`,
0,200 sur `dev-temporal.json`) et #89 « un marché aux fleurs animé dans une rue »
(AP 0,278 puis 0,300). La catégorie `complexe` reste la plus faible sur les deux
splits (`dev` temporel R@1 80 %, R@5 100 %, mAP 0,802 ; `test` scellé R@5 80 %).

Les points forts sont les requêtes d'objet + attribut et les scènes bien cadrées ; les
points faibles sont les scènes très génériques, les relations spatiales fines et les
actions temporelles (un embedding d'image fixe ne modélise pas le mouvement). Aucune
règle spéciale par requête n'est utilisée.

## 5. Performance, taille, robustesse

Mesures sur l'index v2 final (503 images + 78 vidéos, 7 505,8 s de vidéo, 14 716
segments : 6 474 objets + 8 242 frames) :

| Métrique | Cible SPEC | Mesure v2 | Statut |
|---|---|---|---|
| Temps d'indexation | ≤ 5 min / h de vidéo | **459,6 s** pour 503 images + 2,085 h de vidéo (7,66 min au total) → **3,7 min/h** (ffmpeg/CUDA ; repli OpenCV plus lent) | ✅ |
| Pic VRAM (requête) | ≤ 3,5 Go | **0,78 Go** alloué, 0,80 Go réservé (fp16) | ✅ |
| Latence requête | ≤ 1 s | **87 ms** médian (p95 92 ms `dev` temporel ; 86 ms / 120 ms `test` scellé), embedding compris ; première requête ~0,4–0,7 s (chargement des vecteurs + warm-up CUDA) ; démarrage ~6,9 s | ✅ |
| Taille d'index | ≤ 50 Mo / h de vidéo | **71,37 Mo** au total (14,67 Mo base + 56,70 Mo vignettes) ; part vidéo ≈ 46,56 Mo vignettes + 9,79 Mo vecteurs = 56,35 Mo pour 2,085 h → **27,0 Mo/h** ; ensemble 34,2 Mo/h | ✅ |
| Incrémentalité | ne pas réindexer | 581 médias, 2 doublons SHA-1 éventuels gérés, média modifié remplacé ; testé | ✅ |
| Déterminisme | ordre identique | tri `(-score, seg_id)`, testé | ✅ |
| 20 entrées variées | 0 crash | 16 images (formats/tailles/sombre/vertical) + 4 vidéos muettes, 0 erreur | ✅ |
| 100 % local | aucune requête réseau | serveur/CLI sans appel externe ; CSP `'self'`, 0 requête externe au navigateur | ✅ |

### 5.1 Taille d'index et compression

- Base SQLite : 14,67 Mo (14 716 vecteurs int8 de 768 octets ≈ 11,3 Mo de données
  brutes, plus tables segments/médias/index, zéro page libre).
- Vignettes : 56,70 Mo pour 14 716 JPEG (frames 192 px q55, crops 240 px q62).
- Détail par type de média : images 1 966 segments (10,14 Mo crops + 1,51 Mo vecteurs) ;
  vidéos 12 750 segments (46,56 Mo crops + 9,79 Mo vecteurs, 7 739 frames + 5 011
  objets, 2 669 pistes).
- Passage v1 → v2 : vecteurs int8 (2× plus compacts que fp16) + vignettes 192/240 px
  q55/62 ramènent la part vidéo de ~71 Mo/h estimé à ~27 Mo/h ; la cible ≤ 50 Mo/h est
  tenue sur le corpus v2.
- Schéma `INDEX_SCHEMA_VERSION=3`, `VECTOR_ENCODING="int8"`. Les anciens index v2
  (schéma 2, fp16) sont refusés avec un message demandant `--reset` ; migration sans
  perte non implémentée (le corpus se réindexe en ~8 min).

### 5.2 Tests et CI

- **85 tests pytest** verts en ~16 s sans GPU ni téléchargement de poids :
  - `tests/test_tracking.py` : IoU, association même label, trous temporels, cuts,
    découpe 30 s, meilleur crop, appariement glouton global ;
  - `tests/test_index.py` : schéma/migration, méta et refus de modèle incompatible,
    vecteurs int8, écriture atomique/rollback, doublons SHA-1, incrémental, espaces
    `object`/`frame`, fusion `max`/`weighted`/`context`/`rrf`/`zscore`, agrégation
    temporelle gaussienne et option `none`, dédoublonnage image/vidéo, diversification
    `max_per_media`, filtres, tri, facettes, décodeur vidéo ffmpeg + repli OpenCV,
    20 entrées variées, déterminisme ;
  - `tests/test_bench.py` : validation, intégrité scellée du benchmark v2 (hashes,
    108 requêtes, 214 cibles, 32 cibles vidéo), correspondance ±2 s, erreur temporelle,
    doublons, AP multi-cibles, agrégation, indice de confiance (positif/négatif/faible,
    arrondi au seuil), `run_bench` de bout en bout ;
  - `tests/test_cli.py` : avertissement « Correspondance ténue » du rendu texte de
    `search` (présent si `low`, absent sinon) ;
  - `tests/test_query.py` : normalisation, pliage des accents/élisions, phrases et
    adjectifs, articles anglais protégés, mélange pondéré/désactivation d'expansion ;
  - `tests/test_web.py` : assets Vite hachés, polices auto-hébergées sans URL externe,
    CSP et en-têtes, HEAD, `/api/stats` (instantané de démarrage mis en cache),
    validation `q`/`top`/filtres, `/api/search` et bloc `confidence`, `/api/frame/<seg_id>`
    (image, objet vidéo, frame, 400/404), Range explicite/ouverte/suffixe, `416`,
    traversée de répertoire bloquée, routes crop/média, `_resolve_corpus`.
- **CI GitHub Actions** (`.github/workflows/ci.yml`) : job `test` (Python 3.12,
  PyTorch CPU, dépendances, `pytest -q`, vérification `--version`/`--help` des commandes
  CLI) et job `frontend` (Node 22, `npm ci`, `npm run build`, vérification que
  `findme/webui/` est identique aux sources). Aucun GPU, poids ou corpus requis.

## 6. Interface web v2

Le serveur `findme/web.py` (stdlib, `ThreadingHTTPServer`, écoute par défaut
`127.0.0.1:8765`) :

- valide `q` (≤ 300 caractères), `top` (1..100), `media`, `space`, `label`, `sort` ;
  renvoie `400` avec un message JSON clair ;
- expose `/`, `/assets/<fichier haché>`, `/favicon.svg`, `/api/stats` (statistiques +
  facettes de labels, instantané calculé au démarrage et mis en cache pour ne pas
  bloquer une recherche concurrente), `/api/search`, `/api/frame/<seg_id>`,
  `/crop/<seg_id>`, `/media/<media_id>` ;
- `/api/search` renvoie `confidence` (`level` = `normal` / `low` / `none`, `top_score`
  arrondi à 3 décimales, `threshold=0.125`), calculé sur le meilleur score des
  résultats renvoyés puis arrondi avant comparaison ; l'interface affiche
  `.confidence-banner` (`role="status"`, « Correspondance ténue ») quand
  `level == "low"`, sans masquer le top-k ; le CLI texte affiche le même avertissement
  et `search --json` expose le même bloc `confidence` que l'API ;
- `/api/frame/<seg_id>` renvoie le segment demandé, sa frame parente, les dimensions du
  média, le type et toutes les boîtes de la frame avec `selected` pour le segment
  cliqué — base de l'overlay de bounding boxes image/vidéo ;
- gère `HEAD`, `Range` (bornes, ouvertes, suffixe `bytes=-N`), `206`, `416`, streaming
  par blocs et `Cache-Control` adapté ;
- protège l'accès aux médias (résolution sous `corpus_root`, refus `403` hors racine),
  applique CSP `default-src 'self'` (plus `object-src 'none'`, `base-uri 'none'`,
  `frame-ancestors 'none'`), `nosniff`, `no-referrer`, `DENY` ;
- sérialise inférence et accès SQLite par un verrou `RLock` ; `corpus_root` est stocké
  dans `meta`.

Le frontend est une application **React 19 + Vite 7 + TypeScript** (sources dans
`frontend/`, 0 routeur, 0 bibliothèque UI/icônes, SVG inline) compilée dans
`findme/webui/` : `index.html`, `favicon.svg`, `assets/index-<hash>.js`,
`assets/index-<hash>.css` et polices WOFF2 hachées. Le bundle versionné permet la démo
sans Node ; `npm run build` (`tsc --noEmit && vite build`) reproduit exactement les
fichiers en CI. Détail du design system et de l'accessibilité dans
[`DESIGN.md`](DESIGN.md) ; polices et licences dans [`docs/FONTS.md`](docs/FONTS.md).

Vérifications Playwright/Chromium headless (`scripts/ui_audit.py`, **23 contrôles
PASS** ; `scripts/capture_screenshots.py` pour les **9 captures** `docs/screenshots/`
desktop/mobile, dont `09-confiance-faible.png`) : accueil, soumission d'exemple,
facette et réinitialisation de l'URL, modale image avec overlay SVG et liste de
boîtes, modale vidéo avec seek sur `t_best` (segment 0:20), navigation ←/→ et
fermeture Échap avec restauration du focus, `inert` posé/retiré, état vide, bannière
de confiance (`role="status"`, « correspondance ténue », contraste), 0 message
console, 0 requête hors origine, polices locales chargées. Contrastes : tous les
textes porteurs de sens ≥ 4,5:1 (table des tokens dans `DESIGN.md`).

Ces scripts Playwright sont des outils de démonstration liés au corpus/index v2 :
`ui_audit.py` prend la requête positive depuis le premier exemple de la page mais
utilise la négative de calibration `une girafe sur un toit enneigé` ; les scénarios de
`capture_screenshots.py` et `make_storyboard.py` emploient des requêtes fixes et des
liens profonds `seg=…` du corpus v2 scellé. Toute divergence avec l'index échoue aux
assertions au lieu de produire une capture silencieusement fausse.

Le **storyboard 16:9** du scénario vidéo de 90 s (`docs/VIDEO-SCENARIO.md`) est
reproductible par `python3 scripts/make_storyboard.py` : captures réelles 1920×900
prises sur le serveur local puis composition de 9 planches 1920×1080
(`docs/storyboard/01-titre.png` … `09-fermeture.png`) avec les polices OFL
embarquées.

## 7. Limites et écarts par rapport à `SPEC.md`

| Point SPEC / roadmap | État v2 | Justification / suite |
|---|---|---|
| Corpus 2–5 h vidéo + ~500 images | 2,085 h (78 vidéos) + 503 images | Cible images tenue, cible vidéo partiellement ; reproductibilité par manifeste SHA-256 ; métriques à confirmer sur corpus plus large |
| Taille index ≤ 50 Mo/h vidéo | ~27 Mo/h (part vidéo) ; 34,2 Mo/h au total | Atteint grâce aux vecteurs int8 et vignettes compactes (D-009) |
| Latence ≤ 1 s | 87 ms médian à chaud (`dev` temporel) ; ~6,9 s chargement froid ; ~0,4–0,7 s première requête | Le serveur charge le modèle une fois et met les vecteurs en cache ; démarrage à froid signalé |
| Indexation ≤ 5 min/h | 3,7 min/h (ffmpeg/CUDA) | Dépend de ffmpeg + GPU CUDA ; repli OpenCV plus lent |
| Test évalué une seule fois | Oui | `test` évalué une fois après gel moteur (`test.json`), **avant** agrégation temporelle et indice de confiance ; non relancé ; `dev` utilisé pour toutes les ablations |
| Requêtes négatives | FP@10 100 %, scores bas | Pas de rejet binaire ; indice de confiance doux à 0,125 : signale 3/4 négatives `dev` et 5/50 positives (10 %, dont 4 trouvées au rang 1) ; non mesuré sur `test` |
| Détecteur open-vocab sur `dev` | Non retenu / non mesuré | Téléchargement OWLv2 bloqué (~1,6 Mo en 150 s) ; architecture per-query incompatible avec ≤ 1 s ; Faster R-CNN conservé (D-011) |
| Storyboard / scénario vidéo | Livrés | `docs/VIDEO-SCENARIO.md`, 9 planches `docs/storyboard/` 1920×1080, `scripts/make_storyboard.py` |
| Agrégation temporelle multi-frames | Implémentée et mesurée sur `dev` | Lissage gaussien ±2 s σ=1 s avant fusion : `dev` R@1 84→88 %, R@5 98→100 %, mAP 0,871→0,899 ; non validée sur `test` scellé (non relancé) |
| Ré-ranker local | Non implémenté | Aucun candidat compatible 4 Go/latence démontré ; piste v3 |
| 20 entrées variées | 20/20 en test synthétique | Les 581 médias du corpus couvrent formats/orientations/sans personne |
| 100 % local | Oui à l'exécution | Premier téléchargement des poids/corpus = étape d'installation ; 0 requête externe au navigateur |
| Pas de reconnaissance faciale / ReID / VLM / SAM | Respecté | Décisions D-001 à D-011 ; détection COCO générique uniquement |
| Licence code MIT | Oui | `LICENSE` ; médias Wikimedia crédités dans `docs/CREDITS.md` ; polices OFL |

## 8. Reproductibilité

```bash
./scripts/demo.sh                                         # corpus v2 + index + bench dev + UI
./.venv/bin/python scripts/fetch_corpus.py --manifest benchmark/v2/corpus_manifest.json
./.venv/bin/python -m findme.cli index corpus --reset
./.venv/bin/python -m findme.cli bench --split dev --summary \
    --out benchmark/v2/results/dev-temporal.json
./.venv/bin/python -m findme.cli bench --split dev --temporal-agg none --summary \
    --out benchmark/v2/results/dev-no-temporal.json
./.venv/bin/python -m findme.cli bench --split dev --no-expand --summary \
    --out benchmark/v2/results/dev-noexpand.json
./.venv/bin/python -m findme.cli bench --split dev --max-per-media 0 --summary \
    --out benchmark/v2/results/dev-all-segments.json
# test déjà évalué une seule fois : benchmark/v2/results/test.json (ne pas relancer)
./.venv/bin/python -m pytest -q
cd frontend && npm ci && npm run build
# avec le serveur lancé :
python3 scripts/ui_audit.py --base-url http://127.0.0.1:8765 --out-dir out/ui-audit
python3 scripts/capture_screenshots.py --base-url http://127.0.0.1:8765 --out-dir docs/screenshots
python3 scripts/make_storyboard.py --base-url http://127.0.0.1:8765 --out-dir docs/storyboard
```

Rapports versionnés : `benchmark/v2/results/{dev-temporal,dev-no-temporal,dev,dev-noexpand,dev-all-segments,test}.json`
et `benchmark/v2/SEALED.json`. Le benchmark v1 (`benchmark/results/`) reste consultable
comme historique des décisions D-001 à D-006.
