# Feuille de route — Find-me v2

> Décisions prises le 25 décembre 2026 après échange avec le porteur du projet.
> Ce document sert de trace écrite avant le chantier v2 : domaine du benchmark,
> protocole d'évaluation, interface et améliorations du moteur.

## 1. Cap retenu

Find-me reste un **moteur de recherche visuel local texte → images/vidéos**, pas un
RAG. Objectifs v2 :

1. remplacer le benchmark de démonstration v1 par un **benchmark v2 plus robuste**
   (nouveau corpus libre, nouvelles requêtes, split scellé) ; on ne passe pas de temps
   à réparer les cibles du v1 ;
2. améliorer le moteur de façon **mesurée sur `dev`** : ranking, agrégation temporelle,
   compression de l'index, exploitation des bounding boxes ;
3. refondre l'interface avec **React + Vite + TypeScript**, servie localement sans CDN,
   avec un design system propre et vérifié visuellement ;
4. conserver **100 % local à l'exécution**, sans clé API, sans reconnaissance faciale,
   sans ReID, sans VLM génératif.

Ancien benchmark conservé comme historique (`benchmark/v1` / rapports existants) ;
ses chiffres ne servent plus de test final.

## 2. Domaine et corpus v2

### Domaine choisi

**« Vie urbaine, transports et lieux publics »**, avec des thèmes secondaires
(nature/animaux, vie quotidienne, événements publics) pour couvrir :

- objets et attributs (véhicules, vêtements, couleurs, mobilier urbain) ;
- scènes et ambiances (rue commerçante, gare, marché, parc, plage, pluie…) ;
- actions et événements (personnes qui marchent, montent dans un bus, traversent,
  dansent, jouent…) ;
- relations spatiales/temporelles et requêtes multi-objets.

**Justification.** Ce domaine est proche des cas d'usage du SPEC (archives,
B-roll, conformité), le détecteur COCO y est pertinent, Wikimedia Commons fournit
des médias libres créditées en quantité et les requêtes peuvent être riches et
variées sans identification de personnes.

### Sources et éthique

- Source principale : **Wikimedia Commons** (licences CC / domaine public), API
  publique sans clé API. Wikimedia autorise un usage documenté avec crédits ; chaque
  fichier conserve sa licence d'origine dans `docs/CREDITS.md`.
- Scènes publiques et médias sous licence ; **aucune reconnaissance faciale, aucun
  ReID, aucun ciblage individuel**. Pas de contenu illégal ou attentatoire.
- Réseau utilisé uniquement pour le téléchargement initial des médias, des poids de
  modèles et des paquets npm. Aucune requête réseau au fonctionnement.
- Manifeste exact versionné (`benchmark/v2/corpus_manifest.json`) pour une
  reproductibilité complète.

### Taille visée

- **2 h de vidéo** (extensible à 3–5 h si la qualité/disponibilité le permet) :
  priorité 720p+, ~50–80 fichiers de durées variées, caméra fixe ou mobile, jour/nuit,
  intérieur/extérieur, avec et sans audio, formats `.webm/.mp4/.ogv` (transcodage
  local si nécessaire) ;
- **500 images** variées (orientations, résolutions, scènes sans personne, hard
  negatives, objets seuls ou en contexte) ;
- indexation avec le pipeline local existant, mesures de durée/VRAM/taille.

## 3. Benchmark et protocole v2

- **100 requêtes** en français : **50 `dev`** pour régler, **50 `test`** gelées.
- Répartition stratifiée (dans les deux splits) :
  - objet + attribut ;
  - scène / ambiance ;
  - action / événement ;
  - relation spatiale ou temporelle ;
  - requête complexe / multi-cibles.
- **8 requêtes négatives** séparées (aucune cible dans le corpus) pour observer la
  calibration, sans polluer R@k/mAP principaux.
- Annotation :
  - images : cibles exhaustives ;
  - vidéos : intervalles `(media, t0, t1)` vérifiés sur planches contact ;
  - tolérance ± 2 s, hit = recoupement de l'intervalle ;
  - annotation assistée par scripts (métadonnées, contacts, détections) puis
    vérification visuelle ; méthode et limites documentées honnêtement.
- **Split gelé** : manifeste + requêtes commités avec hash SHA-256 dans
  `benchmark/v2/SEALED.json` avant le réglage. `test` n'est évalué qu'en fin de cycle.
- Le harnais `findme bench` est étendu :
  - conserver R@1/R@5/R@10, mAP@10, doublons@10, erreur temporelle, latences ;
  - résultats **par catégorie de requête** ;
  - **intervalles de confiance bootstrap** (95 %) sur R@k et mAP ;
  - rappel des cibles vidéo et taux de requêtes sans cible retrouvée ;
  - requêtes négatives : taux de faux positifs/marge de score.
- L'ancien test v1 devient simple historique ; aucun réglage v2 dessus.

## 4. Frontend et design

- **React + Vite + TypeScript** dans `frontend/`.
- Pourquoi React : complexité croissante (overlay de boîtes, lecteur vidéo synchronisé,
  facettes/filtres, états d'URL, états de chargement/erreur, vues d'annotation) ;
  composants réutilisables, typage et maintenance plus simples à mesure que l'UI
  grandit.
- **Aucun CDN** : bundle compilé localement dans `findme/webui/` (assets servis par le
  serveur Python stdlib). `dist` versionné pour que la démo une commande ne demande
  pas Node à l'exécution ; CI vérifie que le build depuis les sources fonctionne.
- Sécurité conservée : CSP `default-src 'self'`, `nosniff`, `DENY`, pas de requêtes
  externes, validation API, Range/HEAD, etc.
- **Skills de design installés** dans `.opencode/skills/` :
  - `frontend-design` depuis `anthropics/skills` (référence de direction artistique) ;
  - `awesome-design` / collection `VoltAgent/awesome-claude-design` (MIT) comme
    inspiration de design system, sans cloner une marque.
  - licences et sources conservées.
- `DESIGN.md` propre au projet : direction « salle de projection / table lumineuse
  d’archive », tokens couleur/typo/espacement, composants, états, accessibilité,
  responsive, mouvement réduit. Typographies libres hébergées localement (aucun CDN).
- Vérification visuelle Playwright : desktop/mobile, clavier, focus, contrastes,
  captures pour le README.

### Fonctionnalités UI v2

- recherche avec états chargement/erreur/vide ; filtres média/espace/libellé/tri ;
  facettes ; URL partageable + historique ;
- grille de résultats avec vignette, extrait, type, timestamp ;
- **modale avec overlay de bounding boxes** sur image et vidéo (boîte du segment
  sélectionné, libellé + score, option toutes les boîtes de la frame) ;
- lecteur vidéo : seek sur `t_best`, lecture bornée/boucle du segment, sans autoplay
  sonore, fallback format ;
- navigation clavier, focus trap, `inert`, reduced motion, contrastes.
- Détection : conserver Faster R-CNN MobileNetV3 320 pour le baseline v2. Étudier un
  détecteur open-vocabulaire **séparément** sur `dev` (VRAM ≤ 3,5 Go, latence,
  licence, gain) ; ne l'adopter que s'il est mesuré comme meilleur.

## 5. Améliorations moteur mesurées

Toutes les innovations sont évaluées sur `dev` uniquement, puis validées une fois sur
`test` scellé.

### Ranking / recherche

- fusion contexte et poids recalibrés sur v2 dev ;
- agrégation temporelle multi-frames (score de piste/fenêtre) pour les requêtes vidéo ;
- expansion de requêtes FR/EN ou synonymes, locale (pas de clé API, latence mesurée) ;
- ré-ranker local éventuel si compatible 4 Go VRAM et latence ≤ 1 s ;
- analyse d'erreurs par catégorie.

### Index et performances

- **compression des vecteurs** (int8 avec échelle, ou équivalent) et **vignettes plus
  compactes** pour viser ≤ 50 Mo/h de vidéo ;
- mesurer qualité/latence/VRAM avant/après, mettre à jour le schéma/meta si besoin ;
- conserver la compilation ffmpeg/CUDA et le repli OpenCV ;
- objectifs : indexation ≤ 5 min/h, latence < 1 s, VRAM ≤ 3,5 Go.

## 6. Ordre d'exécution

1. Écrire cette feuille de route et la committer.
2. Installer les skills de design, créer `DESIGN.md`.
3. Construire le corpus v2 (sélection, téléchargement, crédits, manifeste).
4. Construire les requêtes v2 + outil/scripts de vérification ; geler le split et le
   hash.
5. Mesurer le baseline v2 (`dev`) avec le moteur actuel.
6. Implémenter et mesurer les améliorations moteur (ranking, compression, boxes) ;
   évaluer `test` une seule fois.
7. Refondre l'interface React + design system, vérifier avec Playwright.
8. Mettre à jour tests, CI, README (très soigné), TECHNICAL, DECISIONS, CREDITS,
   résultats JSON et captures ; commits fréquents et push sur `main`.

## 7. Contraintes et non-objectifs

- Pas de RAG, pas de génération de contenu, pas de VLM génératif en v1/v2.
- Pas de reconnaissance faciale, pas de ReID, pas de biométrie.
- Pas de clé API, pas de service cloud ; aucune requête réseau à l'exécution.
- Pas de réglage sur `test` ; honnêteté sur les écarts et limites.
- Code sous licence MIT ; médias sous leurs licences Wikimedia créditées.

## 8. Statut de réalisation (26 décembre 2026)

| Étape | Statut | Preuve / écart |
|---|---|---|
| 1. Feuille de route + skills design | ✅ | `docs/ROADMAP-V2.md`, `.opencode/skills/`, `DESIGN.md`, `docs/FONTS.md` |
| 2. Corpus v2 | ✅ | 503 images + 78 vidéos, 1 303,4 Mo, 2,085 h, manifeste SHA-256, `docs/CREDITS.*` |
| 3. Benchmark v2 scellé | ✅ | 100 positives (50/50) + 8 négatives, 214 cibles, `SEALED.json` vérifié par test |
| 4. Baseline v2 `dev` | ✅ | `benchmark/v2/results/dev-noexpand.json` (R@1 64 %, mAP 0,716) |
| 5. Améliorations mesurées | ✅ | Expansion FR→EN (poids 0,7), diversification 1/média et **agrégation temporelle gaussienne** (±2 s, σ = 1 s) : `dev` R@1 **88 %**, R@5 **100 %**, R@10 **100 %**, mAP **0,899**, 87 ms ; index int8 + vignettes → 27 Mo/h vidéo ; **indice de confiance doux** (0,125) : 3/4 négatives et 10 % de positives signalées, dont 4 positives trouvées au rang 1 (D-012, D-013). **Non fait** : ré-ranker local, rejet binaire des négatives |
| 6. Détecteur open-vocab séparé | ⏸️ reporté | Poids OWLv2 non téléchargeables dans l'environnement ; architecture per-query incompatible ≤ 1 s ; Faster R-CNN conservé (D-011) |
| 7. Évaluation `test` unique | ✅ | `benchmark/v2/results/test.json` : R@1 64 %, R@5 92 %, R@10 96 %, mAP 0,691, doublons 0 % ; 2 requêtes sans hit@10 ; 8 négatives FP@10 100 % documentées |
| 8. Frontend React + design | ✅ | `frontend/` (React 19 + Vite 7 + TS), bundle `findme/webui/`, overlay bbox image/vidéo, bannière de confiance, 9 captures Playwright desktop/mobile, audit 23 contrôles, 0 requête externe |
| 9. Tests, CI, docs | ✅ | 85 tests pytest, CI 2 jobs (Python + build frontend vérifié), README/TECHNICAL/DECISIONS/CREDITS/FONTS à jour ; commit + push `main` |
| 10. Scénario et storyboard vidéo | ✅ | `docs/VIDEO-SCENARIO.md` (90 s, variantes 30 s / 9:16), 9 planches 1920×1080 `docs/storyboard/`, `scripts/make_storyboard.py` |

Contraintes v2 respectées : 100 % local à l'exécution, aucune clé API, pas de RAG ni de
VLM génératif, pas de reconnaissance faciale/ReID, code MIT, médias Wikimedia crédités,
polices OFL auto-hébergées. Écarts et limites détaillés dans `README.md`,
`TECHNICAL.md` §7 et `docs/DECISIONS.md` (D-007 à D-011).
