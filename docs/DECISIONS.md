# Journal des décisions — Find-me

Chaque décision structurante est consignée ici avec son contexte, les options
envisagées, le choix retenu, sa justification (sources vérifiées) et la mesure
qui permettra de la confirmer ou de la remettre en cause. Les mesures complètes
sont dans `TECHNICAL.md`.

---

## D-001 — Modèle texte ↔ image : SigLIP 2 ViT-B/16-256 en fp16

**Contexte.** Contrainte matérielle : RTX 3050 Laptop 4 Go (pic ≤ 3,5 Go), requêtes
FR et EN, exécution 100 % locale, projet sous licence MIT (poids réutilisables).
Le pipeline existant utilisait déjà `google/siglip2-base-patch16-256` en fp32.

**Options évaluées (état 2025-2026).**

| Option | Taille | Licence | FR | Verdict |
|---|---:|---|---|---|
| `google/siglip2-base-patch16-256` | 375 M | Apache-2.0 | 109 langues (90 % EN) | **retenu** |
| `google/siglip2-base-patch16-384` | 375 M | Apache-2.0 | idem | candidat A/B, +2,25× calcul |
| SigLIP 2 NaFlex B/16 | 375 M | Apache-2.0 | idem | meilleur sur documents/aspects, un peu en retrait en retrieval naturel |
| SigLIP 2 So400m | ~1,13 Md | Apache-2.0 | idem | ~2,3 Go fp16 seule : trop serré avec le détecteur sur 4 Go |
| Jina CLIP v2 | 865 M | CC-BY-NC-4.0 | très bon | licence non commerciale + ~4 Go VRAM |
| MetaCLIP 2 | 0,4–2 Md | CC-BY-NC-4.0 | très bon | licence incompatible MIT |
| MobileCLIP2 | 75–445 M | Apple AMLR | non multilingue | pas de FR |

**Choix.** Conserver SigLIP 2 ViT-B/16-256 comme modèle par défaut. Passage en
`float16` sur GPU (fallback fp32 sur CPU), `torch.inference_mode()`, normalisation
L2 côté Python. Le nom du modèle, la dimension et la version de schéma sont
stockés dans la table `meta` ; un index produit avec un autre modèle est refusé
avec un message demandant `--reset`.

**Justification.** Meilleur compromis licence permissive / multilingue / VRAM.
Le papier SigLIP 2 montre que la variante fixe B/16-256 bat légèrement NaFlex en
retrieval naturel (COCO T→I 53,2 vs 51,1), et que 384 apporte ~1,4 pt pour
2,25× de calcul : gain insuffisant avant d'avoir corrigé le suivi, la fusion et
le dédoublonnage. Mesure locale : 1,50 Go de VRAM en fp32, ~0,79 Go en fp16 à la
requête, contre 4 Go disponibles.

**Mesure.** A/B dev possible (`--model`) sur index séparés ; le bench rapporte
R@1/R@5/mAP/latence par configuration. Le gain d'un modèle plus lourd ne sera
retenu que s'il bat SigLIP 2 B/16 sur le split dev sans dépasser 3,5 Go.

**Sources.** https://huggingface.co/blog/siglip2 ;
https://arxiv.org/html/2502.14786 ;
https://huggingface.co/docs/transformers/model_doc/siglip2 ;
https://huggingface.co/jinaai/jina-clip-v2 ;
https://arxiv.org/html/2507.22062v2 ;
https://github.com/apple-aiml-research/ml-mobileclip ;
https://leaderboard.mteb.org/benchmark/MIEB-Multilingual.

---

## D-002 — Deux espaces réels (`object` / `frame`), fusion et dédoublonnage

**Contexte.** L'index v0 stockait les 326 frames vidéo dans l'espace `object`
(1212 vecteurs `object`, zéro `frame`), rendant toute fusion et toute baseline
« frame seule » impossibles. Le dédoublonnage était absent : jusqu'à 9 doublons
sur 10 résultats sur « une foule de personnes » (10 crops `person` de la même
image).

**Options.** (a) un seul espace mélangé ; (b) deux espaces avec score max ;
(c) somme pondérée objet + contexte frame parente ; (d) RRF ; (e) z-score par
espace.

**Choix.**
- Corriger l'écriture : `vectors(seg_id, space)` avec `object`/`frame`, clé
  primaire composite, index par espace, et lien `segments.frame_seg_id` vers la
  frame parente (celle où le crop représentatif a été détecté), `segments.t_best`.
- Recherche avec sur-échantillonnage, puis fusion configurable
  (`max`, `weighted`, `context`, `rrf`, `zscore`). Par défaut : `context`
  (score objet = `w_obj * cos_objet + w_ctx * cos_frame_parent`, frame = cos
  frame), poids réglés sur dev uniquement.
- Dédoublonnage : une seule occurrence par image ; pour les vidéos, fusion des
  intervalles qui se chevauchent ou sont à ≤ 2 s ; tri déterministe
  `(-score, seg_id)`.
- Cache numpy en RAM par espace, `argpartition` pour les candidats.

**Justification.** Des analyses sur l'index v0 montrent 70–90 % de doublons dans
le top 10 et une fragmentation massive des pistes (117/205 pistes d'une seule
frame à 1 img/s). Le crop seul perd le contexte (« dans la rue »), la frame seule
perd l'attribut (« robe rouge ») : la somme pondérée combine les deux sans VLM.
RRF et z-score restent disponibles pour l'A/B.

**Mesure.** Doublons@10, R@1/R@5/mAP, erreur temporelle médiane sur dev pour
chaque schéma de fusion ; le schéma retenu est gelé avant d'évaluer test.

---

## D-003 — Suivi, échantillonnage et budget d'indexation

**Contexte.** Tracker IoU maison : association gloutonne dépendante de l'ordre,
seuil IoU 0,3 trop strict à 1 img/s, trous comptés en frames, découpe 30 s
retardée (piste de 31 s observée), aucune détection de changement de plan,
décodage OpenCV de toutes les frames, pistes d'une frame indexées.

**Choix.**
- Association globale triée par IoU décroissant (glouton sur paires), même
  label uniquement.
- Trous temporels (`max_gap = 2,6 s`), découpe propre à 30 s avant association,
  hook `cut()` appelé aux changements de plan (différence moyenne sur miniature
  64×36, seuil 34, écart minimal 0,35 s).
- Filtrage des pistes isolées : `hits >= 2` ou score ≥ 0,90 ; plafond de 20
  détections par frame, triées par score.
- Temporel réel `t = idx / fps`, échantillonnage 1 img/s + cuts ; frames et
  crops stockés redimensionnés (frame ≤ 256 px JPEG 72, crop ≤ 320 px JPEG 80).
- Indexation atomique par média (rollback + nettoyage des crops en cas d'échec),
  incrémentale par SHA-1 et détection des fichiers modifiés.

**Justification.** Réduit le bruit et la taille d'index, rend les segments
exploitables et respecte l'esprit de la SPEC (1 img/s + coupes de plan, pistes
≤ 30 s). La détection de cut sur miniatures évite une dépendance ffmpeg
supplémentaire à l'exécution tout en restant locale.

**Mesure.** Part de pistes d'une frame, durée moyenne, taille d'index par heure
de vidéo, temps d'indexation par heure, pic VRAM ; cibles SPEC ≤ 50 Mo/h,
≤ 5 min/h, ≤ 3,5 Go.

---

## D-004 — Protocole d'évaluation et jeu de requêtes 40 (20 dev / 20 test)

**Contexte.** Le jeu v0 contenait 30 requêtes (15/15), dont l'id 30 « un chien »
était un doublon exact de l'id 1 dans le split test (fuite dev/test), des cibles
incomplètes (16 chiens sur ~37 images de chiens, une seule robe rouge, une seule
rue), une requête mal nommée (« rue enneigée » ciblant des lacs gelés), des
timestamps vidéo imprécis, et aucune métrique de doublon/temporelle.

**Choix.**
- 40 requêtes uniques, 20 dev et 20 test, FR (quelques variantes EN) ; aucune
  requête ni quasi-doublon entre splits.
- Cibles images exhaustives pour la requête ; cibles vidéo `(media, t0, t1)`
  vérifiées sur planches contact (échantillonnées toutes les 2–4 s).
- Hit = résultat dont le média correspond et dont l'intervalle `[t_start,t_end]`
  recoupe `[t0−2 s, t1+2 s]` (sans contrainte temporelle pour une image).
- Métriques : Recall@1, Recall@5, mAP@10 multi-cibles (chaque cible ne compte
  qu'une fois ; dénominateur `min(nb_cibles, 10)`), doublons@10 = part de
  résultats du top 10 partageant média + chevauchement/≤ 2 s avec un résultat
  mieux classé, erreur temporelle médiane (|t_best − borne cible la plus
  proche| pour les hits vidéo), latence à chaud.
- Baselines : `frame` seule (= image entière sans détection/suivi), `object`
  seule, fusion ; comparaison CLIP vit-b/32 sur la baseline image entière.
- Le split dev sert à régler (poids de fusion, seuils) ; test n'est évalué
  qu'en fin de cycle et reporté tel quel, écarts compris.

**Justification.** Sans annotation exhaustive ni définition explicite des
doublons, les chiffres ne sont pas comparables. La séparation dev/test et un
critère de hit symétrique (±2 s) sont ceux de la SPEC.

**Sources (protocoles).** SPEC §6 ; conventions de retrieval (Recall@k, mAP@k
multi-cibles, dédoublonnage par média) ; planches de contrôle locales
`out/contact/`.

---

## D-005 — Interface web locale : outil de recherche, accessible et fiable

**Contexte.** Audit UX de l'existant : la modale (attribut `hidden`) s'affiche au
chargement car écrasée par `.modal { display: grid }` ; la pill de score couvre
toute la vignette (top/left + bottom/right) ; `/` vole le focus quand la modale
est ouverte ; pas d'états chargement/erreur/vide, pas de `r.ok`, pas d'annulation
des requêtes concurrentes, pas de `popstate`, pas de focus trap, pas de
`prefers-reduced-motion`, contrastes insuffisants (#7c6cff sur blanc = 3,86:1),
`top` non validé, Range suffixe cassé (`bytes=-500`), lecture vidéo non
maîtrisée (autoplay sonore, pas de clamping, pas de fallback).

**Choix.**
- Front statique sans CDN ni framework, CSP `default-src 'self'`.
- P0 : `[hidden] !important`, positions de badges explicites, `:focus-visible`,
  skip link, `role=search`, titres de section, `aria-live`, `prefers-reduced-motion`,
  contraste corrigé, cibles ≥ 44 px, formatage H:MM:SS et décimales FR,
  libellés de classes FR.
- Recherche : `AbortController` + séquence, états `idle/loading/success/empty/error`,
  squelette + barre de progression, `pushState`/`replaceState` + `popstate`,
  `?q=&media=&space=&label=&sort=&top=&seg=`.
- Serveur : validation stricte de `top` (1..100) et `q` (≤ 300), Range suffixe
  et `416`, streaming par blocs, `HEAD`, requête SQL jointe unique pour les
  détails, verrou autour de l'inférence et de SQLite, racine corpus stockée en
  base (`meta.corpus_root`), filtres `media`/`space`/`label`/tri avant top-k,
  facettes dans `/api/stats`.
- Modale : focus trap + `inert`, restauration du focus, `aria-labelledby`,
  précédent/suivant (←/→), pas d'autoplay sonore, seek fiable sur `t_best`,
  lecture de segment avec bornes et boucle, fallback format non lisible,
  copie timestamp/lien/chemin.
- Lecteur : `requestAnimationFrame` pour la boucle, clamp à la durée, gestion
  `waiting/canplay/error`.

**Justification.** Corrige des défauts reproductibles (vérifiés sous Firefox
headless) et aligne l'interface sur les cas d'usage A (forensique/conformité) et
B (archives). Aucune dépendance réseau à l'exécution.

**Mesure.** Vérification navigateur (captures desktop/mobile dans `docs/screenshots/`),
tests HTTP sur Range/validation, checklist accessibilité du rapport UX, absence
de requêtes réseau externes.

**Sources.** WAI-ARIA Authoring Practices (dialog modal, focus trap) ;
WCAG 2.2 (contrastes, focus visible, reduced motion, cibles tactiles) ;
recommandations UI de recherche (états vides, skeletons, filtres facettés,
déduplication visuelle des résultats).

> **Note v2.** Les exigences UX, HTTP, sécurité et accessibilité de D-005 restent
> valables ; l'interface a été réécrite en React + Vite + TypeScript pour la v2
> (D-010). Le benchmark de 40 requêtes de D-004 est conservé comme historique ; le
> protocole v2 est décrit dans D-007.
>
> **Actualisation.** L'UI compte désormais 9 captures (`docs/screenshots/`), un audit
> Playwright à 23 contrôles et une bannière de confiance douce (D-013).

---

## D-006 — Décodage vidéo rapide (ffmpeg + CUDA) pour tenir la cible d'indexation

**Contexte.** L'index v2 final décodait toutes les frames avec
`cv2.VideoCapture.read()` et redimensionnait chaque frame en Python pour détecter les
changements de plan. Mesure initiale : **241,6 s** pour 158 images + 14 vidéos
(712,6 s de vidéo), soit ≈ 20 min par heure de vidéo, très au-dessus de la cible SPEC
« 1 h indexée en ≤ 5 min ». Le profil montrait que le décodage OpenCV représentait
~75 % du temps sur la vidéo longue (Pyrkon, 205 s à 60 i/s, 608×1080).

**Options.**

1. Conserver OpenCV tel quel : sémantique exacte, mais cible de performance non tenue.
2. Décoder avec ffmpeg en MJPEG/raw et laisser le `select` ffmpeg choisir les frames
   (`eq(mod(n,step),0)` + score `scene`) ; n'envoyer que les frames échantillonnées.
3. Décoder toutes les frames ffmpeg vers Python pour reproduire au pixel près la
   détection de cut OpenCV : coût de transfert élevé (plusieurs Go par heure de vidéo).
4. Décoder sans CUDA : gain partiel (~2×), toujours au-dessus de la cible.

**Choix.** Option 2, avec repli automatique sur OpenCV si ffmpeg est absent ou échoue
(`FINDME_FFMPEG=0` force le repli). Expression `select` :
`eq(mod(n,step),0) + gt(scene,0.3)*gte(t-prev_selected_t,0.35)`, sortie
`image2pipe` MJPEG (`-q:v 2`) lue en streaming, timestamps via `showinfo` (`pts_time`).
Les frames périodiques restent `n % step == 0` ; les cuts sont détectés par ffmpeg
(seuil `scene=0.3`, écart minimal 0,35 s) et clôturent les pistes comme avant. Le
décodage matériel `-hwaccel cuda` est testé une fois par processus et utilisé s'il
fonctionne ; sinon ffmpeg CPU, puis OpenCV.

**Justification.** ffmpeg ne transmet que les ~1–2 frames/s utiles au lieu de décoder et
redimensionner toutes les frames en Python ; le MJPEG compacte le pipe (30 Mo au lieu de
405 Mo pour Pyrkon) et la détection de cut `scene` reste du même ordre (2 429 segments
contre 2 429, un écart d'une frame sur deux vidéos longues). Aucune dépendance Python
supplémentaire : ffmpeg est déjà requis par la SPEC pour l'échantillonnage vidéo.

**Mesure.** Index complet reconstruit en **56,3 s** (contre 241,6 s), soit **4,7 min/h**
de vidéo, pic VRAM 0,94 Go (inchangé). Métriques finales (test) : R@1 80 %, R@5 95 %,
mAP@10 0,707, doublons 0 % (avant optimisation : 85 % / 95 % / 0,712 / 0 %). Les deux
passages sont reportés dans `TECHNICAL.md` §4.3 ; le test a été réévalué après ce
changement de code, sans modification des requêtes, poids ou seuils. Le gain est
conditionné à la présence de ffmpeg et d'un GPU CUDA : le repli OpenCV reste
fonctionnel mais lent (~20 min/h).

**Sources.** Documentation officielle des filtres ffmpeg (`select`, `showinfo`,
score `scene`) : https://ffmpeg.org/ffmpeg-filters.html ; accélération matérielle
ffmpeg : https://trac.ffmpeg.org/wiki/HWAccelIntro ; mesures locales
`index/stats`, profils cProfile et rapports `benchmark/results/`.


---

## D-007 — Benchmark et corpus v2 scellés

**Contexte.** Le benchmark v1 (40 requêtes, 172 médias, 11,9 min de vidéo) avait été
construit rapidement pour la démo : catégories absentes, pas de négatives, pas
d'intervalles de confiance, corpus trop petit pour distinguer les améliorations. La
roadmap v2 demande un benchmark plus robuste et un corpus principalement vidéo
(2–5 h) + ~500 images, pour un moteur texte → images/vidéos local (pas un RAG).

**Options.**
1. Réparer les cibles v1 : rejeté (coût élevé, biais conservés).
2. Construire un corpus v2 Wikimedia Commons « vie urbaine, transports, lieux
   publics » avec un manifeste exact et des crédits générés.
3. Ajouter un benchmark v2 séparé, gelé par hash, avec split `dev`/`test` et
   négatives, et conserver v1 comme historique.

**Choix.** Option 3.

- **Corpus** : 503 images + 78 vidéos = 581 médias, 1 303,4 Mo, 7 505,8 s de vidéo
  (~2 h 05), 33 thèmes. Manifeste `benchmark/v2/corpus_manifest.json` avec URL exacte
  de téléchargement et SHA-256 par fichier (hash
  `f9990b44…5a6c26a`) ; `scripts/fetch_corpus.py --manifest` vérifie les SHA-256.
  Crédits régénérés dans `docs/CREDITS.md` / `docs/CREDITS.json`.
- **Requêtes** : 100 positives françaises (50 `dev` / 50 `test`), 5 catégories ×
  10 par split (`objet_attribut`, `scene`, `action`, `relation`, `complexe`) ; 8
  négatives séparées (4/4). 214 cibles dont 32 intervalles vidéo (tolérance ±2 s),
  182 images exhaustives.
- **Mesures** : R@1/R@5/R@10, mAP@10 multi-cibles, doublons@10, erreur temporelle,
  rappel cibles vidéo@10, requêtes sans hit@10, IC 95 % bootstrap (2 000 tirages),
  faux positifs@k et score max médian sur les négatives, latences.
- **Scellement** : `benchmark/v2/SEALED.json` avec SHA-256 des requêtes
  (`7a58c81e…20d5f93ca`) et du manifeste ; test pytest d'intégrité ; `test` évalué une
  seule fois après gel du moteur.
- Rapport : `benchmark/v2/SEALED.json`, `queries.json`, `corpus_manifest.json`,
  `results/`.

**Justification.** Le domaine est proche des usages du SPEC (archives, B-roll), le
détecteur COCO y est pertinent, Wikimedia Commons fournit des médias libres créditées
en quantité et les requêtes peuvent être variées sans identification de personnes.
Le split scellé et les négatives séparées évitent le sur-ajustement et rendent les
écarts visibles ; 2,085 h de vidéo (au lieu de 3–5 h) et 1,3 Go sont un compromis
assumé pour rester créditable et rapide à télécharger.

**Mesure.** `dev` : R@1 84 %, R@5 98 %, mAP@10 0,871 ; `test` (une seule évaluation) :
R@1 64 %, R@5 92 %, R@10 96 %, mAP@10 0,691, doublons 0 %, erreur temporelle médiane
0 s ; négatives FP@10 100 % avec scores bas (0,09–0,14). Les IC 95 % sont larges
(n=50). Détails dans `TECHNICAL.md` §2, §4.

**Sources.** Wikimedia Commons API et licences par fichier (CC BY, CC BY-SA, CC0,
domaine public, FAL) ; protocole retrieval (Recall@k, mAP@k multi-cibles, IC bootstrap,
dédoublonnage par média) ; planches contact de vérification vidéo ; `SPEC.md` §6.

---

## D-008 — Expansion locale FR→EN et diversification par média

**Contexte.** Sur le `dev` v2, les requêtes françaises sont comprises par SigLIP 2
(multilingue) mais les légendes des images Wikimedia sont majoritairement anglaises et
les libellés COCO sont anglais. Par ailleurs, sans limite par média, une même vidéo
longue place plusieurs extraits proches dans le top 10 (doublons sémantiques) et
ralentit la recherche.

**Options.**
1. Traduction par service/API ou modèle génératif : exclu (pas de clé, pas de réseau,
   latence, licence).
2. Ne rien faire : baseline retenue pour comparaison (`--no-expand`).
3. Lexique local français → anglais générique + mélange pondéré des embeddings des
   deux textes (original 0,3 / variante 0,7), sans API.
4. Diversification : garder le meilleur extrait par média (`DEFAULT_MAX_PER_MEDIA=1`),
   au lieu de tout laisser dans le top-k (`0`).

**Choix.** Options 3 + 4, mesurées séparément sur `dev` uniquement. Les poids de fusion
contexte 0,6/0,4 sont conservés tels quels (réglés sur `dev` v1) pour éviter de
multiplier les réglages. La diversification s'applique aux images et aux vidéos ;
`--max-per-media 0` désactive la limite.

**Justification.** Aucun appel réseau ni clé API ; embarras de deux textes dans un seul
batch SigLIP, coût négligeable. La protection des articles anglais (`a`, `the`) évite
les traductions parasites des requêtes anglaises ; les accents français (`à`, `thé`)
restent traduits. Le lexique reste générique, sans règle liée à une requête du bench.

**Mesure (`dev`, 50 positives).**

| Configuration | R@1 | R@5 | R@10 | mAP@10 | Sans hit@10 | Recherche médiane |
|---|---:|---:|---:|---:|---:|---:|
| Sans expansion (`--no-expand`) | 64,0 % | 94,0 % | 98,0 % | 0,716 | 1 | 77,4 ms |
| Sans diversification (`--max-per-media 0`) | 84,0 % | 94,0 % | 96,0 % | 0,842 | 2 | 117,7 ms |
| **Final (expansion + 1/média)** | **84,0 %** | **98,0 %** | **100,0 %** | **0,871** | **0** | **75,4 ms** |

Test scellé (une évaluation) : R@1 64 %, R@5 92 %, R@10 96 %, mAP 0,691, doublons 0 %.
Rapports : `benchmark/v2/results/dev.json`, `dev-noexpand.json`, `dev-all-segments.json`,
`test.json`. Tests : `tests/test_query.py`, `tests/test_index.py`.

**Sources.** SigLIP 2 (multilingue, Apache-2.0) ; `findme/query.py`, `findme/index.py`,
`findme/config.py` ; mesures locales.

---

## D-009 — Index compact : vecteurs int8 et vignettes 192/240 px

**Contexte.** L'index v1 dépassait la cible de taille (≈ 71 Mo/h de vidéo estimé) à
cause des vecteurs fp16 (1 536 octets/vecteur) et de vignettes plus grandes. Le corpus
v2 (2,085 h de vidéo, 503 images) devait viser ≤ 50 Mo/h vidéo sans dégrader la
qualité mesurée.

**Options.**
1. Garder fp16 + vignettes actuelles : taille ~2× supérieure, cible non tenue.
2. Quantifier les vecteurs en int8 (échelle 127, ±127) et réduire les vignettes
   (frames 192 px q55, crops 240 px q62).
3. Compression DB (VACUUM/page_size) ou suppression des crops : gain limité ou perte
   d'information.

**Choix.** Option 2 : `INDEX_SCHEMA_VERSION=3`, `VECTOR_ENCODING="int8"`,
`VECTOR_SCALE=127` ; `CROP_MAX_SIDE=240`, `CROP_JPEG_QUALITY=62`,
`FRAME_MAX_SIDE=192`, `FRAME_JPEG_QUALITY=55`. Les anciens index (schéma 2) sont
refusés avec un message demandant `--reset`.

**Justification.** Un vecteur normalisé quantifié sur 8 bits perd très peu en cosinus
tout en divisant par deux la taille des vecteurs ; les vignettes servent à l'affichage
et au crop, pas au ré-encodage (les embeddings sont stockés). La réindexation complète
v2 reste rapide (~8 min) et reproductible.

**Mesure.** Index final : **71,37 Mo** (14,67 Mo base + 56,70 Mo vignettes) pour
2,085 h de vidéo + 503 images. Part vidéo : 46,56 Mo vignettes + 9,79 Mo vecteurs
= 56,35 Mo → **27,0 Mo/h** (cible ≤ 50 Mo/h tenue) ; ensemble 34,2 Mo/h. Qualité :
cosinus fp32 ↔ int8 déquantifié **0,9980** en moyenne (min 0,9979) sur 48 crops réels.
Métriques `dev`/`test` avec l'index int8 : 84 % / 98 % / 100 % mAP 0,871 (`dev`),
64 % / 92 % / 96 % mAP 0,691 (`test`). Tests : `test_vectors_are_stored_int8`.

**Sources.** Quantification int8 scalaire (échelle 127) ; mesures locales
`index/`, `findme/index.py`, `benchmark/v2/results/`.

---

## D-010 — Interface React/Vite/TypeScript et design system « salle de projection »

**Contexte.** L'UI v1 (HTML/CSS/JS statique) gérait déjà recherche, filtres, modale et
lecteur, mais la roadmap v2 demande l'overlay de bounding boxes, un lecteur synchronisé
sur `t_best`, des facettes/URL, des états complets, un design system documenté et une
vérification visuelle. Le front grossit et doit rester 100 % local (aucun CDN) et
maintenable.

**Options.**
1. Continuer en JS statique : simple mais duplication d'état (URL, résultats, modale,
   boîtes) de plus en plus difficile à tester.
2. React + Vite + TypeScript, compilation dans `findme/webui/` versionné, sans
   bibliothèque UI ni routeur, polices libres auto-hébergées.
3. Framework avec CDN ou composants tiers : exclu (CSP `default-src 'self'`, poids,
   appels externes).

**Choix.** Option 2. Sources dans `frontend/` (React 19, Vite 7, TypeScript 5.8) ;
bundle compilé dans `findme/webui/` (`index.html`, `favicon.svg`,
`assets/index-<hash>.js|css`, WOFF2 hachés) ; design system **salle de projection**
documenté dans `DESIGN.md` (tokens, contrastes ≥ 4,5:1, typographies Bricolage
Grotesque / Instrument Sans / IBM Plex Mono sous OFL 1.1 dans
`frontend/src/assets/fonts/`, licences versionnées, voir `docs/FONTS.md`).
Endpoints serveur ajoutés : `/assets/*`, `/favicon.svg`, `/api/frame/<seg_id>` ;
CSP inchangée sur le principe (`default-src 'self'`, `object-src 'none'`,
`frame-ancestors 'none'`). Overlay de boîtes SVG (segment sélectionné en ambre, autres
boîtes de la frame en menthe pointillée, option « toutes les boîtes »), modale avec
`inert`, focus trap/restauration, Échap/←/→, lecteur vidéo seek `t_best`, lecture bornée
et boucle, états chargement/erreur/vide, filtres + facettes dans l'URL.

**Justification.** React simplifie la gestion d'état composable (URL ↔ filtres ↔
résultats ↔ modale ↔ frame/boxes) et le typage ; Vite produit un bundle statique
compact sans CDN ; `findme/webui/` versionné garde la démo « une commande » sans Node
à l'exécution ; la CI reconstruit et vérifie l'absence de divergence. Les polices sont
auto-hébergées pour garantir la CSP et l'usage hors ligne.

**Mesure.** `npm run build` (tsc + Vite) ~1,3 s ; 9 captures Playwright desktop/mobile
(`docs/screenshots/01…09`, dont la bannière de confiance), vérifications : 0 erreur
console, 0 requête externe, `inert` posé/retiré, focus restauré, `currentTime` vidéo
sur `t_best`, overlay SVG présent, contraste des tokens ≥ 4,5:1 ; 85 tests pytest dont
assets/polices/CSP/`/api/frame` ; job CI `frontend`.

**Sources.** Skills `.opencode/skills/frontend-design` et
`.opencode/skills/awesome-design` (inspiration, sans cloner de marque) ; WAI-ARIA
Authoring Practices (dialog), WCAG 2.2 AA ; Google Fonts (Bricolage Grotesque,
Instrument Sans, IBM Plex Mono, OFL 1.1).

---

## D-011 — Détecteur open-vocab : non retenu, Faster R-CNN conservé

**Contexte.** La roadmap v2 demandait de conserver Faster R-CNN MobileNetV3 320 comme
baseline et d'étudier séparément un détecteur open-vocab (ex. OWLv2 / OWL-ViT) sur
`dev`, avec VRAM ≤ 3,5 Go, latence, licence et gain mesurés avant toute adoption.

**Options envisagées.**
1. Remplacer Faster R-CNN par un détecteur open-vocab au moment de l'indexation, avec
   un vocabulaire fixe (classes génériques) : le choix du vocabulaire redevient un
   réglage, et on perd la propriété open-vocab au bénéfice d'une simple amélioration
   de classes.
2. Détecter à la requête sur les 14 716 segments (ou sur les frames candidates) :
   le détecteur open-vocab doit encoder texte + image pour chaque segmentation ;
   plusieurs centaines de ms par image sur 4 Go → très loin de la cible ≤ 1 s.
3. Étudier OWLv2-base-patch16-ensemble (Apache-2.0, ~600 Mo) sur `dev` pour mesurer
   VRAM/latence/gain avant décision.

**Constat de l'étude.** Le téléchargement des poids OWLv2 dans l'environnement de
mesure a été interrompu (1,6 Mo obtenus en 150 s, accès Hugging Face très lent) ;
aucune mesure VRAM/latence fiable n'a donc pu être produite dans ce cycle. L'analyse
d'architecture (option 2) exclut de toute façon une détection par requête à ≤ 1 s, et
l'option 1 ne serait justifiée que par un gain mesuré sur `dev` qui reste à établir.

**Décision.** Conserver Faster R-CNN MobileNetV3 Large 320 FPN (COCO, 20 détections
max, seuil 0,45) pour la v2 ; ne pas intégrer de détecteur open-vocab sans mesure
préalable sur `dev`. Étude à reprendre dans un environnement où les poids sont
disponibles : charger OWLv2-base en fp16, mesurer pic VRAM (cible ≤ 3,5 Go), latence
par image (GPU 4 Go), qualité open-vocab sur les cibles `dev` (rappel des concepts
hors COCO), puis décider séparément. Le reste du moteur (SigLIP 2 sur crops et
frames) fournit déjà une recherche ouverte sur les régions détectées.

**Justification.** Pas d'adoption sans mesure ; priorité donnée aux gains déjà
mesurés (expansion, diversification, int8, UI) et au respect des 4 Go de VRAM.
L'écart est documenté dans `README.md` et `TECHNICAL.md`.

**Sources.** Roadmap v2 ; papiers OWL-ViT / OWLv2 (licences Apache-2.0 à vérifier sur
la fiche modèle) ; contrainte matérielle RTX 3050 4 Go ; journal de téléchargement
local.


---

## D-012 — Agrégation temporelle gaussienne des scores vidéo

**Contexte.** Le benchmark v2 `dev` (50 positives, 4 négatives) plafonnait à R@1
84 %, R@5 98 %, mAP@10 0,871 avec la configuration expansion + diversification. Les
points faibles étaient des requêtes vidéo (`action`, `complexe`) où le bon instant est
entouré de frames proches mais non ciblées : le score d'un segment isolé peut être
légèrement inférieur à celui d'un autre plan, alors que le voisinage temporel confirme
la scène. C'était la dernière piste de la roadmap v2 restée non implémentée.

**Options.**
1. Ne rien faire : la diversification par média apportait déjà l'essentiel.
2. Score de piste global (max ou moyenne sur toute la piste ≤ 30 s) : trop grossier,
   écrase les distinctions entre instants d'une même piste.
3. Lissage gaussien des scores bruts par frame/objet vidéo avant fusion et classement :
   `score(t) = Σ w(t−t_i)·score_i / Σ w(t−t_i)`, demi-fenêtre ±2 s, σ = 1 s, images
   fixes inchangées. Noyaux par média précalculés et mis en cache.
4. Modèle vidéo dédié (embedding de clips) : hors budget VRAM/latence et non mesurable
   sans poids additionnels.

**Choix.** Option 3, avec option `--temporal-agg none` pour l'ablation et le réglage
`TEMPORAL_WINDOW=2.0`, `TEMPORAL_SIGMA=1.0` dans `findme/config.py`. Aucun changement
de schéma d'index, aucune réindexation nécessaire. Le split `test` n'est **pas**
relancé : il reste scellé et évalué une seule fois (`test.json`).

**Justification.** Un embedding d'image fixe ne capte pas le mouvement, mais la
continuité temporelle est une information disponible gratuitement dans l'index vidéo
existant (frames ~1 img/s + cuts). Le lissage renforce un pic local isolé et réduit le
bruit des frames voisines sans changer le classement relatif entre médias. Les images
fixes ne sont pas modifiées (pas de faux voisin). Le coût est d'environ 1 ms par
requête, avec des noyaux en cache.

**Mesure (`dev`, 50 positives).**

| Configuration | R@1 | R@5 | R@10 | mAP@10 | Sans hit@10 | Recherche médiane | Total médian (p95) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `--temporal-agg none` | 84,0 % | 98,0 % | 100,0 % | 0,871 | 0 | 77,2 ms | 87,9 ms (130,2 ms) |
| **Gaussien ±2 s, σ = 1 s** | **88,0 %** | **100,0 %** | **100,0 %** | **0,899** | **0** | **76,5 ms** | **87,3 ms (92,2 ms)** |

IC 95 % `dev` temporel : R@1 [0,78 ; 0,96], mAP@10 [0,843 ; 0,951]. Par catégorie :
`objet_attribut` R@1 100 % / mAP 0,993 ; `scene` 90 % / 0,926 ; `action` 80 % / 0,853 ;
`relation` 90 % / 0,920 ; `complexe` 80 % / 0,802. Rapports
`benchmark/v2/results/dev-temporal.json` et `dev-no-temporal.json` (après refactor des
noyaux précalculés, mêmes métriques). Tests : `tests/test_index.py`,
`tests/test_bench.py` ; options CLI `--temporal-agg` / `--temporal-window`.

**Sources.** `findme/index.py` (`_build_temporal_kernels`, `_temporal_kernels`),
`findme/config.py`, `findme/bench.py`, `findme/cli.py` ; mesures locales.

---

## D-013 — Indice de confiance doux sur les requêtes négatives

**Contexte.** Les 4 requêtes négatives `dev` renvoyaient toutes un top-k (FP@10
100 %) avec des scores maximaux bas (0,119–0,144) ; sans indice, l'utilisateur ne
pouvait pas savoir que la scène demandée n'existait probablement pas. Un seuil de
rejet binaire appliqué à l'index aurait masqué des résultats utiles : sur `dev`, un
seuil à 0,14 aurait aussi pénalisé 12/50 positives (au moins un résultat sous le
seuil). L'interface ne doit ni inventer ni rejeter à tort.

**Options.**
1. Seuil de rejet dur (renvoyer 0 résultat sous un seuil) : exclu, trop de pertes sur
   les positives et comportement opaque.
2. Ne rien faire : le score est visible mais peu interprétable.
3. Indice de confiance doux : calculer `top_score` sur les résultats et renvoyer
   `confidence.level="low"` sous `LOW_CONFIDENCE_SCORE=0.125`, sans retirer aucun
   résultat. L'UI affiche une bannière « Correspondance ténue » (`role="status"`)
   au-dessus de la grille, avec le score et le repère.
4. Calibrer un seuil sur `test` : interdit (test scellé, déjà évalué).

**Choix.** Option 3. `findme/confidence.py` (`assess_confidence`) classe en
`normal` / `low` / `none` ; le meilleur score est arrondi à 3 décimales (précision
affichée) avant la comparaison au seuil, pour qu'un score affiché 0,125 ne soit jamais
classé `low`. `/api/search` et `search --json` exposent
`confidence={level, top_score, threshold}` ; le frontend affiche
`.confidence-banner` quand `level == "low"` et ne masque jamais les résultats ; le CLI
texte affiche le même avertissement. La valeur 0,125 est un repère indicatif issu de
l'observation des scores `dev` (temporel : négatives 0,119–0,123 ; 4e négative à 0,144
laissée `normal`), pas un rejet ni une probabilité.

**Justification.** Honnêteté fonctionnelle : l'utilisateur voit le top-k et
l'avertissement simultanément ; l'API reste exploitable par un client (niveau lisible
sans heuristique côté UI) ; aucune régression sur les résultats positifs (top-k
inchangé) ; aucun coût perceptible (max de la liste).

**Mesure (`dev` temporel).** Négatives : 3/4 signalées `low` (75 %), contre 0/4 sans
agrégation temporelle (scores alors 0,134–0,144). Positives : 5/50 signalées `low`
(10 % : #2, #8, #26, #70 trouvées au rang 1, #65 au rang 5) — bannière affichée sur
10 % des requêtes positives, même lorsque la cible est déjà première, compromis assumé
pour un repère de score bas et non un échec de recherche. `summary.low_confidence_rate`
= 0,1 ; `summary.negatives.low_confidence_rate` = 0,75. Le rapport `test.json` est
antérieur et ne contient pas cette métrique ; il n'a pas été relancé. Tests :
`tests/test_bench.py`, `tests/test_cli.py`, `tests/test_web.py` ; audit UI :
`low_confidence_banner` et contraste 23/23 PASS ; capture
`docs/screenshots/09-confiance-faible.png`.

**Sources.** `findme/confidence.py`, `findme/config.py` (`LOW_CONFIDENCE_SCORE`),
`findme/bench.py`, `findme/web.py`, `findme/cli.py`, `frontend/src/App.tsx` ;
mesures locales.
