# Find-me — Design system « Salle de projection »

> Direction artistique et règles d'interface de Find-me v0.3.0.
> Implémentation : `frontend/src/` (React 19 + Vite 7 + TypeScript), bundle versionné
> dans `findme/webui/`. Vérification visuelle : `docs/screenshots/`.

## 1. Intention

Find-me est une **table lumineuse d'archive** : on décrit ce que l'on cherche, le
moteur projette les extraits correspondants et l'on ouvre la visionneuse comme une
salle de projection privée. L'interface doit donner la même impression qu'une loupe
sur un négatif : fonds sombres vert-noir, lumière ambrée sur l'action et les scores,
signal menthe pour le contexte et la localisation.

Principes directeurs :

1. **Le média d'abord.** La vignette, l'image et la vidéo occupent l'espace ; les
   contrôles sont discrets, alignés et lisibles sans voler la vedette.
2. **Un repère par intention.** Ambre = action / sélection / score ; menthe = contexte,
   facettes, confirmation ; papier = contenu ; rouge = erreur uniquement.
3. **Précision d'archive.** Métadonnées en monospace tabulaire, scores à trois
   décimales, horodatages `H:MM:SS` ou `s`, libellés français constants.
4. **Honnêteté fonctionnelle.** Chaque changement de filtre se voit dans l'URL,
   chaque chargement a un squelette, chaque échec un message et une action de reprise.
5. **Local par construction.** Aucune police, image ou script distant ; la CSP
   `default-src 'self'` est la limite technique, pas une simple convention.

Inspirations : les skills installés dans `.opencode/skills/` (`frontend-design` pour la
direction artistique, `awesome-design` pour la rigueur des tokens et des états), sans
cloner aucune marque. Aucun composant d'une bibliothèque tierce : uniquement React et
du CSS maison, pour maîtriser le poids, l'accessibilité et la CSP.

## 2. Typographie

| Rôle | Police | Usage | Échelle |
|---|---|---|---|
| Display | **Bricolage Grotesque** 400–800 | `h1` d'accueil, titres de résultats, titres de modale, bouton principal | `clamp(46px, 6.6vw, 94px)` pour le hero ; 26–38 px pour les titres de section ; 23–30 px en modale |
| Texte | **Instrument Sans** 400–700 | corps, descriptions, champs, libellés, boutons secondaires | 12–17,5 px ; interligne 1,45–1,62 |
| Méta | **IBM Plex Mono** 400/500 | scores, timestamps, badges, compteurs, raccourcis, identifiants | 10,5–12 px, `font-variant-numeric: tabular-nums` |

- Titres : interlettrage négatif (`-0,02em` à `-0,045em`), interligne serré (0,92 sur
  le hero, 1,05–1,25 ailleurs).
- Aucune police distante : WOFF2 latin/latin-ext auto-hébergés, `font-display: swap`,
  licences OFL 1.1 dans `docs/FONTS.md` et `frontend/src/assets/fonts/licenses/`.
- Hiérarchie simple : un seul `h1` par page (hero à l'accueil, hero compact masqué
  visuellement en vue résultats), `h2` de section, `h3` dans l'inspecteur.

## 3. Couleur et contrastes

Palette sombre unique (pas de thème clair) : l'archive se consulte dans une salle
obscure, et les images ressortent mieux sur un fond neutre très sombre.

| Token | Hex | Rôle | Contraste sur fond principal |
|---|---|---|---|
| `--room` | `#0b110f` | fond général | — |
| `--room-deep` | `#070c0a` | puits de recherche, scène de visionneuse | — |
| `--panel` | `#111c18` | cartes, panneaux, modale | — |
| `--panel-raised` | `#17251f` | champs, surfaces surélevées | — |
| `--paper` | `#f2ebde` | texte principal, icônes | 16,1:1 sur `--room` |
| `--paper-dim` | `#cfc8b9` | texte secondaire | > 11:1 |
| `--muted` | `#9ba79f` | descriptions, libellés | 7,0:1 sur `--panel` |
| `--faint` | `#84918a` | métadonnées discrètes | 5,3:1 sur `--panel`, 4,8:1 sur `--panel-raised` |
| `--amber` | `#f2b56b` | action primaire, sélection, score | 9,6:1 sur `--panel` |
| `--amber-bright` | `#ffd093` | survol de l'ambre | > 11:1 |
| `--amber-ink` | `#221609` | texte sur aplat ambre | 9,8:1 sur `--amber` |
| `--mint` | `#8fd3bf` | contexte, facettes, boîtes non actives, lien local | 10,2:1 sur `--panel` |
| `--danger` | `#e98673` | erreurs uniquement | 6,8:1 sur `--panel` |
| `--line` / `--line-strong` | `rgb(242 235 222 / .10 / .20)` | séparateurs, bordures | décoratif |

Règles : tous les textes porteurs de sens atteignent **≥ 4,5:1** (WCAG 2.2 AA) ; le
score et la sélection utilisent ambre + libellé, jamais la couleur seule ; le focus
clavier est un anneau ambre de 2 px avec décalage de 3 px (`:focus-visible`).

## 4. Espacement, rythme et formes

- Largeur maximale : **1320 px**, gouttières 32 px (16 px sous 640 px).
- Échelle d'espacement base 4/8 : 6, 8, 10, 12, 14, 16, 18, 20, 22, 26, 28, 36, 48.
- Rayons : 6–9 px pour contrôles et badges, 12–18 px pour cartes, panneaux et modale,
  999 px pour pastilles.
- Élévation mesurée : ombres portées profondes uniquement sur la console et la modale ;
  les cartes réagissent par translation de 2 px et bordure ambre au survol.
- Le hero utilise deux colonnes (texte / console) ; la grille de résultats est
  `repeat(auto-fill, minmax(238px, 1fr))` (158 px sur mobile).

## 5. Composants

### 5.1 Barre haute
Marque `find-me` (icône loupe dans un cadre + point ambre), statistiques d'index en
pastille monospace, badge « 100 % local » en menthe. La barre reste au-dessus du
contenu, sans menu caché.

### 5.2 Console de recherche — « Table de projection »
- Carte à bordure renforcée, liserés pointillés en haut et en bas (rappel d'une piste
  de film), voyant ambre, titre et compteur de corpus.
- Formulaire unique : icône loupe, champ texte (300 caractères max, `type=search`,
  `enterKeyHint`), bouton ambre « Rechercher ». Le raccourci `/` ramène le focus au
  champ hors champs de saisie.
- Cinq exemples cliquables en puces bordées ; le clic lance immédiatement la requête.
- En vue résultats, la console devient une **barre collante compacte** (titre, aide et
  exemples masqués) pour laisser la place aux résultats.

### 5.3 Filtres et facettes
Barre unique dans un panneau : listes `<select>` (type de média, espace indexé, objet
détecté, tri, nombre de résultats), bouton « Réinitialiser » dès qu'un filtre diffère
du défaut, puis rangée de puces de facettes (top 10 des libellés détectés) avec
`aria-pressed`. Chaque changement met l'URL à jour (`pushState`) et relance la
recherche ; un libellé actif absent du top 10 reste proposé dans la liste.

### 5.4 Carte résultat
Bouton entier (clavier + clic), vignette 4:3, badges superposés en monospace :
espace (`objet`/`scène`) à gauche, score à droite, durée/timestamp en bas à gauche pour
les vidéos. Sous la vignette : titre (objet détecté ou « scène »), nom de fichier
tronqué, type et instant. L'image a un repli textuel si elle échoue.

### 5.5 Visionneuse modale
- Dialogue `role="dialog" aria-modal="true"`, fond flouté, **`inert`** sur la page
  sous-jacente, focus piégé, Échap ferme, ←/→ navigue entre résultats, focus rendu à
  la carte d'origine.
- Deux colonnes desktop : scène (image ou `<video controls>` avec bornes du segment)
  et inspecteur (type, temps, score, boîte sélectionnée, liste des boîtes, actions).
  Sous 820 px, la modale occupe tout l'écran et devient défilable verticalement.
- **Overlay de boîtes** en SVG superposé aux dimensions natives du média : boîtes non
  actives en menthe pointillée, boîte active/sélectionnée en ambre plein avec halo ;
  étiquettes monospace lisibles sur toute image. Case « Toutes les boîtes » (cochée par
  défaut pour une scène entière, décochée pour un objet) ; cliquer une ligne de la liste
  active la boîte correspondante.
- **Vidéo** : pas d'autoplay ; à l'ouverture, `currentTime = t_best` ; « Lire le
  segment » borne la lecture à l'intervalle ±0,25 s (ou ±1,5 s si l'instant est isolé) ;
  « Boucle dans le segment » reboucle en fin d'intervalle ; le seek est appliqué dès les
  métadonnées disponibles. Les contrôles natifs restent disponibles pour les formats
  supportés ; un échec de lecture est signalé par un toast.
- Actions : copier le lien partageable (`?seg=…`), copier le chemin (+ `[t=… s]` pour
  une vidéo), ouvrir le média dans un onglet local.

### 5.6 États
- **Chargement** : barre de progression indéterminée + 8 cartes squelette animées.
- **Vide** : panneau centré, titre avec la requête, conseil adapté (filtres actifs ou
  reformulation), actions « Effacer les filtres » / exemple.
- **Erreur** : panneau distinct en rouge, message serveur, bouton « Réessayer ».
- **Confiance faible** : quand le meilleur score d'une recherche, arrondi à 3 décimales
  comme à l'affichage, reste sous le repère indicatif (`confidence.level == "low"`,
  seuil 0,125 côté API), une bannière `.confidence-banner` (`role="status"`) s'affiche
  entre la barre de recherche et la grille : pastille « ≈ », titre « Correspondance
  ténue », texte avec le score et le repère. Elle **ne masque aucun résultat** et
  n'apparaît pas pour une recherche vide ou en erreur. Voir
  `docs/screenshots/09-confiance-faible.png`.
- **Toast** : confirmation de copie ou d'échec, `role="status"`, disparition 3,2 s.

## 6. Mouvement

- Transitions courtes (0,12–0,2 s) sur bordures, couleurs et translation des cartes ;
  zoom de vignette 0,35 s ; fondu de la modale 0,18 s ; barre de progression balayée
  1,15 s.
- `@media (prefers-reduced-motion: reduce)` neutralise animations et transitions
  (durée 0,001 ms), supprime le défilement fluide et les translations/zooms au survol.
- Le défilement vers les résultats utilise `behavior: auto` si mouvement réduit.

## 7. Accessibilité (WCAG 2.2 AA visé)

- Structure : lien d'évitement « Aller à la recherche », un `h1`, sections nommées,
  `role="search"`, `role="list"`/`listitem` pour la grille, libellés explicites sur
  tous les champs.
- Clavier : `/` focus la recherche, Tab suit l'ordre logique, `:focus-visible` visible,
  modale piège le focus et le restaure, Échap/←/→ fonctionnent, aucun piège hors modale.
- Annonces : `aria-live="polite"` sur le résumé de résultats et le toast, `role="alert"`
  sur l'erreur, `aria-pressed` sur facettes et lignes de boîtes, `aria-label`
  descriptif sur les cartes (« Résultat N : … Ouvrir dans la visionneuse »).
- Contrastes : table du §3 ; `--faint` a été éclairci à `#84918a` pour dépasser 4,5:1
  même sur `--panel-raised`.
- Cibles : actions principales ≥ 44 px de haut ; contrôles compacts ≥ 24 px (seuil
  WCAG 2.2 2.5.8) ; champs et selects ont une hauteur minimale de 38–46 px.
- Médias : `alt` descriptif sur l'image de la modale, `alt=""` sur les vignettes
  décoratives accompagnées par le libellé du bouton, repli texte sur erreur d'image.

## 8. Responsive

| Palier | Comportement |
|---|---|
| > 1040 px | hero deux colonnes, grille dense, modale deux colonnes |
| ≤ 1040 px | hero et console empilés (console max 780 px), résultats inchangés |
| ≤ 820 px | modale plein écran, inspecteur sous la scène, défilement vertical |
| ≤ 640 px | gouttières 16 px, grille 2 colonnes minimum 158 px, filtres en grille 2 colonnes, barre de recherche collante pleine largeur, titres de section réduits |

## 9. Vérification

- **Playwright/Chromium headless** (`scripts/ui_audit.py`, **23 contrôles PASS**) :
  accueil, résultats, raccourci `/`, modale image (piège de focus, navigation ←/→,
  Échap + restauration du focus), bannière de confiance (`role="status"`, « ténue »,
  contraste), polices locales, contrastes WCAG AA, `prefers-reduced-motion`, mobile
  390×844 (accueil, résultats, modale), 0 erreur console, 0 requête hors origine.
- **Captures complémentaires** : facettes et reset d'URL, modale image avec overlay,
  modale vidéo avec seek à `t_best` et boîtes, lien profond `?seg=`, état vide.
- **Contrôles automatisés** : `inert` posé et retiré, `currentTime` vidéo proche de
  `t_best`, overlay SVG présent.
- **Tests pytest** : routes statiques/CSP, assets hachés, polices auto-hébergées,
  `/api/frame/<seg>`, Range/HEAD, validation d'API, `max_per_media`, encodage int8,
  expansion de requêtes, harnais de bench.
- Captures versionnées : `docs/screenshots/01-accueil.png` à
  `09-confiance-faible.png`, reproductibles par `scripts/capture_screenshots.py`.
- **Storyboard vidéo** : `docs/storyboard/01-titre.png` à `09-fermeture.png`
  (1920×1080, captures réelles 1920×900 + bandeau de légende), reproductible par
  `scripts/make_storyboard.py` ; récit et direction dans
  [`docs/VIDEO-SCENARIO.md`](docs/VIDEO-SCENARIO.md).

## 10. Build et contraintes

- Source : `frontend/` (`package.json`, `package-lock.json`, `vite.config.ts`,
  `tsconfig.json`, `src/`).
- `npm ci && npm run build` (dans `frontend/`) exécute `tsc --noEmit` puis Vite et écrit
  dans `findme/webui/` : `index.html`, `favicon.svg`, `assets/index-<hash>.js`,
  `assets/index-<hash>.css`, polices WOFF2 hachées. `findme/webui/` est versionné pour
  que la démo n'exige pas Node à l'exécution ; la CI reconstruit et vérifie l'absence
  de diff.
- Dépendances runtime : `react`, `react-dom` uniquement (aucun routeur, aucune
  bibliothèque UI ou d'icônes : les SVG sont inline).
- CSP servie : `default-src 'self'; img-src 'self' data:; media-src 'self';
  style-src 'self'; script-src 'self'; connect-src 'self'; font-src 'self';
  object-src 'none'; base-uri 'none'; frame-ancestors 'none'`.
