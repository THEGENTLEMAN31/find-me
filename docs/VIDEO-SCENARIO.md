# Scénario vidéo — « Retrouvez le plan »

> Présentation de Find-me v0.3.0 en **90 secondes**, format **16:9 1920×1080**.
> Tous les plans d’interface sont réels (serveur local, corpus v2, requêtes
> exécutées) ; aucune maquette ni démo simulée. Les 9 planches du storyboard sont
> dans [`docs/storyboard/`](storyboard/) et se régénèrent avec
> [`scripts/make_storyboard.py`](../scripts/make_storyboard.py).

## 1. Fiche technique

| Élément | Valeur |
|---|---|
| Durée | **1:30** (version longue) ; dérivée 30 s et 9:16 au § 8 |
| Format | 16:9, 1920×1080, 25 ou 30 i/s (captures UI en 60 i/s si ralenti) |
| Langue | Français, sous-titres français (`.srt`) et anglais optionnels |
| Voix | Voix off posée, sans emphase commerciale, ~185 mots (≈ 2 mots/s) |
| Images | Interface Find-me réelle capturée sur `127.0.0.1:8765` + photos du corpus v2 créditées |
| Graphisme | Design system « salle de projection » (`DESIGN.md`) : vert-noir, ambre, menthe, papier ; polices libres Bricolage Grotesque, Instrument Sans, IBM Plex Mono |
| Audio | Nappe douce + clics de clavier et de projection, sans musique sous licence |
| Master | H.264 High, yuv420p, ~10 Mbit/s, AAC 192 kbit/s ; projet d’édition séparé (non versionné) |
| Public | Archivistes, monteurs, bibliothécaires, journalistes, équipes documentaires, curieux de l’IA locale |
| Promesse | **Décrivez une scène en français ; retrouvez le plan, la boîte et l’instant — sans rien envoyer sur Internet.** |

### Ce que l’on veut que le spectateur retienne

1. **Une phrase suffit** : « un train qui traverse un passage à niveau » trouve le
   bon extrait parmi 2 h 05 de vidéo et 503 photos.
2. **Le résultat est actionnable** : timestamp, boîte d’objet, lecteur positionné
   sur le bon instant, lecture bornée, lien profond partageable.
3. **Honnête quand la scène n’existe pas** : une bannière « correspondance ténue »
   prévient sans masquer les résultats.
4. **Tout reste local** : 0 requête réseau à l’exécution, 0 clé API, 4 Go de VRAM,
   87 ms de latence médiane, index de 71 Mo.

## 2. Structure narrative

Le fil rouge est un **brief de montage** : un monteur ou un archiviste doit
retrouver un plan précis avant de finaliser une séquence. Pas de personnage à
l’écran (évite toute question de droit à l’image) : la voix off, l’interface et le
curseur racontent l’action. Trois temps :

- **0:00 → 0:19 — Le problème** : 2 h 05 de vidéo, 503 photos, une scène dont on se
  souvient mais qu’on ne sait pas nommer par un nom de fichier.
- **0:19 → 1:04 — La démonstration** : une phrase, les résultats, le plan ouvert au
  bon instant, la vérification des boîtes sur une image relationnelle.
- **1:04 → 1:30 — La confiance et la preuve** : ce que le moteur fait quand il ne
  trouve pas, les chiffres mesurés honnêtement, la commande pour essayer.

## 3. Storyboard plan par plan

Les planches 1920×1080 correspondantes sont dans `docs/storyboard/` ; elles servent
de référence de cadrage, de texte à l’écran et d’image fixe pour l’animatique.

### Plan 01 — Titre « Retrouvez le plan. » (0:00 → 0:08)

- **Visuel** : [`storyboard/01-titre.png`](storyboard/01-titre.png). Fond vert-noir,
  bandes de pellicule discrètes en haut et en bas. Les trois photos réelles
  (tramway, parapluie rouge et chats, marché aux fleurs) entrent en fondu
  décalé ; la carte requête « un parapluie rouge avec un chat tigré dessous »
  apparaît en dernier.
- **Mouvement** : léger zoom avant (100 → 103 %) sur toute la planche ; la carte
  requête monte de 12 px ; aucun effet « sci-fi ».
- **VO** : « Deux heures de vidéo. Cinq cents photos. Et une scène que vous
  n’arrivez pas à retrouver. »
- **Texte à l’écran** : `Retrouvez le plan.` en très grand ; sous-titre : « 503
  photos, 2 h 05 de vidéo, une phrase en français. »
- **Son** : clic de projecteur, nappe sourde qui démarre.

### Plan 02 — Le brief (0:08 → 0:19)

- **Visuel** : [`storyboard/02-mission.png`](storyboard/02-mission.png). À gauche
  « 2 h 05 de vidéo. 503 photos. Une question. » ; à droite la fiche de mission
  avec la requête `« un train qui traverse un passage à niveau »` qui s’écrit au
  rythme d’une machine à écrire (2 s), puis la rangée de trois vignettes et les
  chiffres `Index local 71 Mo · 14 716 segments` / `2 h 05 de vidéo · 27 Mo/h`.
- **VO** : « Imaginez : un monteur doit retrouver le plan où un train traverse un
  passage à niveau. Pas de nuage, pas de clé API. Juste un dossier local. »
- **Texte à l’écran** : `581 médias` · `78 vidéos` · `0 requête réseau`.
- **Son** : frappe de clavier très légère pendant l’écriture de la requête.

### Plan 03 — L’accueil : décrire (0:19 → 0:29)

- **Visuel** : capture réelle de l’accueil 1920×900 + bandeau de légende
  ([`storyboard/03-accueil.png`](storyboard/03-accueil.png)). Enregistrement
  d’écran : le curseur clique dans le champ, la touche `/` est rappelée par un
  petit badge clavier `[ / ]`, la requête `un train qui traverse un passage à
  niveau` est tapée, puis `Entrée`.
- **VO** : « Find-me va chercher dans les images et dans les vidéos à partir d’une
  phrase, en français. »
- **Texte à l’écran** : bandeau « 03 / 09 — DÉCRIRE : On décrit la scène comme on
  la raconterait. » ; badge `100 % local` entouré brièvement en menthe.
- **Note de capture** : aucune barre d’adresse de navigateur ni onglet visible ;
  l’interface seule, fond sombre.

### Plan 04 — Les résultats : repérer (0:29 → 0:40)

- **Visuel** : capture réelle des résultats 1920×900 + bandeau
  ([`storyboard/04-resultats.png`](storyboard/04-resultats.png)). La grille montre
  le premier résultat `train` (score 0.147, timestamp `0:20 – 0:21`), puis des
  plans de passage à niveau et de trains. Le curseur survole la première carte,
  la met en évidence, puis clique.
- **VO** : « “Un train qui traverse un passage à niveau.” En un dixième de seconde,
  le plan est là, avec son timestamp et son score. »
- **Texte à l’écran** : `Recherche en ~100 ms` (valeur lue à l’écran, ne pas
  truquer ; à chaud sur ce corpus) ; sous-titre du bandeau : « Parmi 14 716
  segments… un seul extrait par média. »
- **Son** : clic de souris discret sur l’ouverture de la carte.

### Plan 05 — La visionneuse vidéo : le bon instant (0:40 → 0:54)

- **Visuel** : capture réelle de la modale vidéo
  ([`storyboard/05-modale-video.png`](storyboard/05-modale-video.png)). La vidéo
  est positionnée sur `t_best = 20,004 s` ; la boîte `train 0.860` est tracée en
  ambre ; le panneau inspecteur affiche `0:20 – 0:21 · meilleur 0:20`.
- **Action à l’écran** : cliquer sur « Lire le segment » (lecture bornée de 1 s,
  boucle activée), laisser tourner 2 s ; cliquer sur « Copier le lien » et montrer
  brièvement le toast de confirmation ; revenir sur l’image fixe de la boîte.
- **VO** : « Un clic ouvre le lecteur au bon instant. La boîte détectée s’affiche,
  le segment peut être lu en boucle, et le lien se partage. »
- **Texte à l’écran** : `segment 0:20 – 0:21` · `train · 0.860`.
- **Son** : aucun son de la vidéo source (muette), léger whoosh au passage à la
  modale.

### Plan 06 — La visionneuse image : vérifier deux objets (0:54 → 1:04)

- **Visuel** : capture réelle de la modale image
  ([`storyboard/06-modale-image.png`](storyboard/06-modale-image.png)). Requête
  `un parapluie rouge avec un chat tigré dessous`, premier résultat : l’image au
  parapluie rouge et aux deux chats, boîte `umbrella 0.998`. Cocher « Toutes les
  boîtes » pour faire apparaître la seconde boîte `cat` : le spectateur voit que
  le moteur a relié les deux objets.
- **VO** : « Même logique pour les images : “un parapluie rouge avec un chat tigré
  dessous” retrouve l’image, puis les boîtes permettent de vérifier. »
- **Texte à l’écran** : `score 0.179` · `umbrella + cat` ; bandeau « VÉRIFIER —
  Deux objets, deux boîtes : parapluie et chat. »
- **Note d’honnêteté** : la requête est une requête réelle du corpus de
  démonstration ; ne pas laisser entendre que le moteur « comprend » la relation
  comme un VLM. Il combine embedding texte→image et détections COCO.

### Plan 07 — Quand la scène n’existe pas (1:04 → 1:13)

- **Visuel** : capture réelle de la requête négative
  [`storyboard/07-confiance.png`](storyboard/07-confiance.png) : `une girafe sur un
  toit enneigé`. La bannière ambre « Correspondance ténue » s’affiche au-dessus
  de la grille : « Le meilleur score (0.119) reste bas pour cette recherche
  (repère indicatif 0.125)… ». Aucun résultat n’est masqué.
- **Mouvement** : cadrer légèrement la bannière (zoom 100 → 118 % vers le centre
  de la bannière), puis revenir au plan large avec le bandeau.
- **VO** : « Et si la scène n’existe pas ? Le moteur ne l’invente pas : une bannière
  “correspondance ténue” prévient, sans masquer les résultats. »
- **Texte à l’écran** : « Indice de confiance doux — 3/4 négatives repérées sur
  `dev`, 10 % de positives signalées. Aucun rejet binaire. »
- **Son** : léger tic-tac / changement de ton, pas de alarme anxiogène.

### Plan 08 — Les chiffres mesurés (1:13 → 1:24)

- **Visuel** : planche animée [`storyboard/08-chiffres.png`](storyboard/08-chiffres.png).
  Les 4 cartes apparaissent l’une après l’autre (0,4 s d’écart) : `88 %` R@1 dev,
  `87 ms` latence médiane, `71 Mo` index, `100 %` local. Le bandeau bas
  « Agrégation temporelle : R@1 84 → 88 · R@5 98 → 100 · mAP 0,871 → 0,899 »
  glisse après les cartes.
- **VO** : « Sur le benchmark scellé, le réglage mesuré sur dev atteint 88 % de
  R@1, en 87 millisecondes, avec un index de 71 mégaoctets. Tout reste sur la
  machine. »
- **Texte à l’écran (obligatoire, petit mais lisible)** : « `dev` : 50 requêtes.
  Test scellé évalué une seule fois avant l’agrégation temporelle : R@1 64 %,
  R@5 92 %, mAP 0,691. Aucun réglage sur `test`. »
- **Note d’honnêteté** : ne jamais citer « 88 % » sans préciser `dev` ; les
  chiffres affichés sont ceux de `benchmark/v2/results/dev-temporal.json` et
  `test.json`, pas des estimations.

### Plan 09 — Fermeture : essayez-le (1:24 → 1:30)

- **Visuel** : planche [`storyboard/09-fermeture.png`](storyboard/09-fermeture.png)
  puis capture de l’accueil en surimpression très discrète. La commande
  `./scripts/demo.sh` s’écrit, le curseur clignote ; badges `Code MIT`,
  `Polices OFL`, `Sans clé ni compte`, `Français ou anglais`. Pied de page :
  `GITHUB.COM/THEGENTLEMAN31/FIND-ME · CORPUS WIKIMEDIA CRÉDITÉ`.
- **VO** : « Find-me. Décrivez la scène. Retrouvez le plan. Essayez-le en local. »
- **Son** : la nappe se résout sur une harmonique douce ; clic de fin.
- **Fondu** : 12 images vers le noir.

## 4. Script voix off (version 90 s)

> Durée cible : 1 min 30. Ton calme, concret, sans superlatifs. Les pauses
> marquées `·` sont des respirations d’environ 0,3 s.

```
[0:00] Deux heures de vidéo. · Cinq cents photos. ·
       Et une scène que vous n’arrivez pas à retrouver.
[0:08] Imaginez : un monteur doit retrouver le plan où un train traverse
       un passage à niveau. · Pas de nuage, pas de clé API. ·
       Juste un dossier local.
[0:19] Find-me va chercher dans les images et dans les vidéos
       à partir d’une phrase, en français.
[0:29] « Un train qui traverse un passage à niveau. » ·
       En un dixième de seconde, le plan est là,
       avec son timestamp et son score.
[0:40] Un clic ouvre le lecteur au bon instant. ·
       La boîte détectée s’affiche, le segment peut être lu en boucle,
       et le lien se partage.
[0:54] Même logique pour les images :
       « un parapluie rouge avec un chat tigré dessous » retrouve l’image,
       puis les boîtes permettent de vérifier.
[1:04] Et si la scène n’existe pas ? · Le moteur ne l’invente pas :
       une bannière « correspondance ténue » prévient,
       sans masquer les résultats.
[1:13] Sur le benchmark scellé, le réglage mesuré sur dev atteint
       88 % de R@1, en 87 millisecondes, avec un index de 71 mégaoctets. ·
       Tout reste sur la machine.
[1:24] Find-me. · Décrivez la scène. · Retrouvez le plan. ·
       Essayez-le en local.
```

### Variante courte 30 s (réseaux / README)

- **0:00–0:05** : plan 01 tronqué — « Retrouvez le plan. »
- **0:05–0:13** : plan 04 — résultats « un train qui traverse un passage à
  niveau » + clic.
- **0:13–0:21** : plan 05 — modale vidéo, boîte, `0:20`, lecture du segment.
- **0:21–0:26** : plan 08 — `88 % dev · 87 ms · 71 Mo · 100 % local` (mention
  `test scellé : 64 % R@1` en sous-titre).
- **0:26–0:30** : plan 09 — `./scripts/demo.sh` + logo.
- **VO** : « Une phrase : “un train qui traverse un passage à niveau.” Le plan
  s’ouvre à 20 secondes, la boîte est déjà là. 87 millisecondes, 100 % local,
  sans clé API. Essayez-le : `./scripts/demo.sh`. »

## 5. Direction artistique et mouvement

- **Palette** : uniquement les tokens de `DESIGN.md` (`#0b110f`, `#070c0a`,
  `#f2b56b` ambre, `#ffd093` ambre clair, `#8fd3bf` menthe, `#f2ebde` papier).
  Le rouge est réservé aux erreurs, jamais décoratif.
- **Typographie** : Bricolage Grotesque pour les titres et les chiffres,
  Instrument Sans pour les phrases, IBM Plex Mono pour les requêtes, scores,
  timestamps et légendes. Les planches du storyboard embarquent déjà les WOFF2
  OFL ; ne pas substituer une police système à la dernière minute.
- **Transitions** : coupes franches entre plans d’interface, fondu enchaîné
  6–8 images entre les planches graphiques. Pas de zoom brusque ; les mouvements
  de curseur sont ralentis à 60–70 % de la vitesse réelle.
- **Curseur** : curseur système visible, déplacement lissé (capture 60 i/s,
  rééchantillonnée à 30 i/s), clic entouré d’un halo ambre de 120 ms.
- **Parallaxe des planches** : 1 à 2 % de drift lent, jamais plus, pour ne pas
  gêner la lecture des textes.
- **Sous-titres** : bande basse centrée, fond `#070c0a` à 80 %, texte papier
  24 px, 2 lignes maximum ; ne jamais superposer aux bandeaux de légende des
  plans 03–07.
- **Rythme** : pas de plan de plus de 14 s ; chaque plan porte une idée et un
  verbe (décrire, repérer, visionner, vérifier, douter, mesurer, essayer).

## 6. Bande-son

- **Nappe** : deux notes tenues (quinte douce), filtre passe-bas, volume très
  bas ; monte d’un demi-ton au plan 04 puis redescend au plan 07.
- **Habillage** : clic de projecteur (plan 01 et 09), clics de souris discrets,
  frappe clavier uniquement au plan 02, whoosh court à l’ouverture des modales.
  Aucun son de la vidéo source n’est diffusé (elle est muette dans la démo).
- **Voix** : voix off traitée (compression douce, EQ passe-haut 80 Hz, de-esser),
  niveau cible −16 LUFS pour la voix avec pics à −1 dBTP ; mix programme
  −14 LUFS.
- **Musique** : composée ou issue d’une banque libre compatible avec la licence
  du projet ; consigner le titre, l’auteur et la licence dans la description de
  la vidéo. Ne pas réutiliser une musique commerciale.

## 7. Textes à l’écran et accessibilité

- Les textes affichés dans les planches sont en français, avec majuscules
  accentuées et espaces insécables devant `:` et `%` (`88 %`, `0:20 – 0:21`).
- Chaque plan possède une alternative texte (ce document) et les planches PNG
  ont des descriptions dans le tableau ci-dessous (à reprendre en `alt` dans le
  montage ou la page projet).
- Les sous-titres `.srt` reprennent mot pour mot la VO ; les chiffres importants
  (`88 %`, `64 %`, `71 Mo`, `87 ms`, `0 %`) sont aussi écrits à l’écran.
- Contraste : texte papier sur fond vert-noir ≥ 16:1 ; ambre sur vert-noir ≥ 9:1 ;
  menthe sur vert-noir ≥ 10:1.
- Version sans son : les sous-titres et les textes à l’écran suffisent à
  comprendre l’histoire ; la version 9:16 reprend les mêmes sous-titres.

## 8. Variantes et dérivés

| Format | Durée | Contenu | Usage |
|---|---|---|---|
| Master 16:9 | 1:30 | 9 plans ci-dessus | Site projet, présentation, GitHub Releases |
| Court 16:9 | 0:30 | Plans 01 → 04 → 05 → 08 → 09 | Réseaux, README, démo rapide |
| Vertical 9:16 | 0:30–0:45 | MOF 01 → 04 → 05 → 08 → 09, titres recentrés | Réseaux sociaux |
| GIF / WebM muet | 0:08–0:12 | Boucle accueil → résultats → modale vidéo | README GitHub (limiter à 4–6 Mo) |
| Affiche | fixe | `docs/storyboard/08-chiffres.png` ou `01-titre.png` | Vignette de la vidéo |

### Table des planches et descriptions `alt`

| Fichier | `alt` suggéré |
|---|---|
| [`01-titre.png`](storyboard/01-titre.png) | Titre « Retrouvez le plan. » avec trois photos du corpus (tramway rouge, chats sous un parapluie rouge, marché aux fleurs) et une requête en français. |
| [`02-mission.png`](storyboard/02-mission.png) | Fiche de mission « un train qui traverse un passage à niveau » au milieu de 2 h 05 de vidéo et 503 photos. |
| [`03-accueil.png`](storyboard/03-accueil.png) | Accueil réel de Find-me : « Décrivez la scène. Retrouvez le plan. » et console de recherche locale. |
| [`04-resultats.png`](storyboard/04-resultats.png) | Résultats réels pour « un train qui traverse un passage à niveau » : premier extrait vidéo à 0:20. |
| [`05-modale-video.png`](storyboard/05-modale-video.png) | Visionneuse vidéo ouverte à 0:20 avec boîte « train 0.860 » et lecteur borné au segment. |
| [`06-modale-image.png`](storyboard/06-modale-image.png) | Visionneuse image du parapluie rouge et des chats, boîte « umbrella » et liste des boîtes. |
| [`07-confiance.png`](storyboard/07-confiance.png) | Recherche négative « une girafe sur un toit enneigé » avec bannière ambre « Correspondance ténue ». |
| [`08-chiffres.png`](storyboard/08-chiffres.png) | Chiffres mesurés sur dev : 88 % R@1, 87 ms, 71 Mo, 100 % local ; note sur le test scellé. |
| [`09-fermeture.png`](storyboard/09-fermeture.png) | Écran final « Essayez-le en local. » avec la commande `./scripts/demo.sh`. |

## 9. Tournage et montage pas à pas

1. **Préparer l’environnement** (voir `README.md`) : corpus v2 téléchargé et
   vérifié, index construit, serveur lancé sans ouvrir de navigateur :
   ```bash
   ./.venv/bin/python -m findme.cli serve --host 127.0.0.1 --port 8765 --no-browser
   ```
2. **Chauffer le serveur** : exécuter une requête une fois pour charger les
   vecteurs et les noyaux temporels ; les captures suivantes montrent ~100 ms
   (les chiffres du plan 08 restent les médianes mesurées sur `dev`, 87 ms).
3. **Régénérer les visuels fixes** (optionnel, déjà versionnés) :
   ```bash
   python3 scripts/capture_screenshots.py --base-url http://127.0.0.1:8765 \
       --out-dir docs/screenshots
   python3 scripts/make_storyboard.py --base-url http://127.0.0.1:8765 \
       --out-dir docs/storyboard
   ```
   `make_storyboard.py` capture l’interface réelle en 1920×900, puis compose les
   9 planches 1920×1080 avec les polices et images embarquées.
4. **Capturer les rushes** (1080p, 60 i/s, sans barre d’adresse) :
   - `03` : accueil → `/` → taper `un train qui traverse un passage à niveau` →
     `Entrée` ;
   - `04` : résultats → survol puis clic sur la première carte ;
   - `05` : modale vidéo `seg=3589` → « Lire le segment » → « Copier le lien » ;
   - `06` : requête `un parapluie rouge avec un chat tigré dessous` → première
     carte → cocher « Toutes les boîtes » ;
   - `07` : requête `une girafe sur un toit enneigé` → laisser la bannière
     apparaître 2 s.
   Utiliser OBS Studio ou `ffmpeg -f x11grab` en 1920×1080 ; désactiver les
   notifications système ; masquer la barre d’onglets et l’URL.
5. **Monter** : ouvrir le storyboard dans l’éditeur (DaVinci Resolve, Shotcut,
   Premiere, CapCut…), poser les rushes à l’intérieur des cadres ou en plein
   écran pour les plans 03–07, ajouter les bandeaux et les transitions, caler la
   VO sur les timecodes du § 3.
6. **Exporter** : H.264 yuv420p, 1920×1080, 25/30 i/s, AAC 192 kbit/s ; vérifier
   la lisibilité des chiffres et des sous-titres sur un écran de téléphone
   (version 16:9) et sur haut-parleur de téléphone (VO + sous-titres).
7. **Publier** : joindre la version 90 s et la version 30 s ; dans la
   description, créditer le corpus Wikimedia (`docs/CREDITS.md`), les polices
   OFL (`docs/FONTS.md`), les modèles SigLIP 2 (Apache-2.0) et Faster R-CNN
   (BSD-3), et rappeler que la démonstration tourne localement.

## 10. Ce qu’il ne faut pas montrer ou dire

- Ne pas présenter Find-me comme un **RAG**, un **VLM** ou un générateur : il
  n’y a ni génération de texte, ni réponse rédigée, ni agent. C’est de la
  recherche visuelle.
- Ne pas dire « 88 % » sans préciser « sur `dev` » ; ne pas laisser croire que le
  split `test` a été réglé ou relancé. Le rapport `test.json` est scellé et
  antérieur à l’agrégation temporelle.
- Ne pas dire que les requêtes négatives sont **rejetées** : le moteur affiche un
  indice de confiance doux, les résultats restent visibles.
- Ne pas montrer de fichier `corpus/` ou `index/` réel contenant des données
  personnelles : le corpus de démonstration est public et crédité, mais pour une
  démo sur un vrai dossier, flouter tout contenu privé.
- Ne pas afficher de reconnaissance faciale ni de suivi de personnes : Find-me
  ne fait ni l’un ni l’autre ; les boîtes affichées sont des classes COCO
  génériques (`person`, `train`, `umbrella`, `cat`…).
- Ne pas truquer les temps d’interface : si une capture montre 100 ms ou 300 ms,
  laisser la valeur réelle ou refaire la capture à chaud ; les chiffres du plan
  08 renvoient aux rapports JSON versionnés.

## 11. Fichiers liés

- [`docs/storyboard/`](storyboard/) — 9 planches 1920×1080.
- [`scripts/make_storyboard.py`](../scripts/make_storyboard.py) — capture +
  composition reproductibles du storyboard.
- [`scripts/capture_screenshots.py`](../scripts/capture_screenshots.py) — captures
  desktop/mobile du README (dont la bannière de confiance).
- [`docs/screenshots/`](screenshots/) — captures 01 à 09.
- [`benchmark/v2/results/dev-temporal.json`](../benchmark/v2/results/dev-temporal.json)
  et [`benchmark/v2/results/test.json`](../benchmark/v2/results/test.json) —
  sources des chiffres.
- [`DESIGN.md`](../DESIGN.md), [`docs/FONTS.md`](FONTS.md),
  [`docs/CREDITS.md`](CREDITS.md) — direction artistique, polices, crédits.
