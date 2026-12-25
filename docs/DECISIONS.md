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
