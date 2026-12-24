# SPEC — Find-me

**Recherche visuelle locale par langage naturel dans des images et des vidéos.**

> Statut : v1.0 (2026-12-24) — contrat validé avant la phase 0.
> Tout écart devra être justifié dans `TECHNICAL.md`.

## 1. Objectif

Find-me indexe un dossier de **photos et de vidéos mélangées** (surveillance, archives,
rushes, bibliothèque personnelle) puis répond à des requêtes en langage naturel :

> « montre-moi les moments où il y a une femme en robe rouge »

Le résultat est une liste de **segments** (une piste d'un objet dans une vidéo, ou un
objet dans une image) avec vignette, fichier source, **timestamp**, et un lecteur qui
saute au bon moment. Tout tourne **localement** (GPU 4 Go), sans cloud.

## 2. Cas d'usage

- **Principal (A)** — recherche forensique / conformité : retrouver dans des heures de
  vidéos les passages correspondant à une description (personne, vêtement, véhicule,
  objet). Gain de temps : heures → secondes.
- **Secondaire (B)** — archives médias / B-roll : retrouver un plan (« foule »,
  « train de nuit ») dans des rushes ou des archives.

## 3. Non-objectifs

- **Aucune reconnaissance faciale ni ReID** : on cherche des attributs d'apparence et
  des objets, jamais « qui est cette personne ».
- Pas de temps réel, pas d'alerte, pas de détection d'infractions.
- Pas de génération de contenu (pas de VLM en v1).
- Pas de cloud : aucune requête réseau à l'exécution.

## 4. Entrées / sorties

| Entrée | Formats |
|---|---|
| Images | jpg, jpeg, png, webp, bmp |
| Vidéos | mp4, mov, mkv, webm, avi |

| Sortie | Forme |
|---|---|
| CLI | `findme search "<texte>" [--top 20] [--json]` |
| Web locale | page HTML sobre et moderne : barre de recherche, grille de résultats (vignette, extrait, timestamp), lecteur qui saute au moment |

## 5. Pipeline

```
dossier mixte (images + vidéos)
  ├─ image ─► détection → crops des objets + frame entière → embeddings SigLIP 2
  └─ vidéo ─► échantillonnage 1 img/s + coupes de plan → détection → tracking IoU
              → pistes = segments (t_start, t_end, crop représentatif) → embeddings
                    └─► index SQLite + vecteurs numpy (FAISS si > 10⁵)
requête texte ─► embedding SigLIP 2 ─► cosine top-k ─► dédoublonnage par piste
              ─► page HTML (vignettes, vidéo, timestamp)
```

### Chunking (unité indexée)
- **Image** : un segment par objet détecté (et un document « frame entière »).
- **Vidéo** : pistes (tracks) issues du suivi ; une piste = un segment ; les pistes
  de plus de 30 s sont recoupées en sous-segments.
- **Échantillonnage vidéo** : 1 image/s + aux changements de plan (ffmpeg).
- **Indexés** : crops d'objets **et** frame entière (deux espaces d'embedding).

### Modèles
| Brique | Choix | Licence | Pourquoi |
|---|---|---|---|
| Détection | Faster R-CNN MobileNetV3 320 (torchvision) | BSD-3 | permis, zéro dépendance en plus, tourne sur 4 Go ; alternative YOLO11n (AGPL) |
| Embedding texte ↔ image | SigLIP 2 ViT-B/16 (multilingue) | Apache-2.0 | léger, comprend FR/EN, bon texte↔image |
| Suivi | IoU tracker maison | — | zéro dépendance, suffisant à 1 img/s |
| Index | SQLite + numpy | — | local, recherche en ms ; FAISS optionnel au-delà de 10⁵ vecteurs |
| VLM / ReID / SAM | non (v1) | — | hors périmètre / pas nécessaire pour des crops rectangulaires |

## 6. Métriques et cibles

### Protocole
- Corpus de démo : 2–5 h de vidéos libres + ~500 images (domaine public / CC),
  créditées.
- Jeu de requêtes annoté à la main : **40 requêtes FR/EN** avec segments attendus
  `(média, t_start, t_end)`, coupé en **20 dev** + **20 test** tenues à part.
- **Hit** = segment retourné recoupant l'intervalle attendu à ± 2 s près.
- Baselines : image entière sans détection/suivi, CLIP vs SigLIP 2.
- Un script unique (`findme bench`) produit tous les chiffres.

### Qualité de recherche
| Métrique | Cible |
|---|---|
| Recall@5 (test) | ≥ 80 % |
| Recall@1 (test) | ≥ 50 % |
| mAP | ≥ 0,50 |
| Doublons dans le top 10 | ≤ 15 % |
| Erreur temporelle médiane | ≤ 3 s |

### Performance
| Métrique | Cible |
|---|---|
| Indexation 1 h de 720p (1 img/s) | ≤ 5 min sur RTX 3050 |
| Latence requête top 20 | ≤ 1 s |
| Pic VRAM | ≤ 3,5 Go |
| Taille d'index | ≤ 50 Mo / h de vidéo |
| Incrémental | ajouter un média ne réindexe pas les autres |

### Robustesse / livraison
| Critère | Cible |
|---|---|
| 20 entrées variées (vertical, sombre, sans personne, sans audio, formats) | 20/20 sans crash |
| Requête vide / sans résultat / accents / majuscules | réponse propre |
| Déterminisme | même requête → même ordre |
| 100 % local | aucune requête réseau à l'exécution |
| Tests | ≥ 35 verts, CI sans GPU |

### Éthique (non négociable)
- Aucune reconnaissance faciale, aucun ReID.
- README avec cadre d'usage (contenus autorisés) ; tout reste local.

## 7. Les 4 critères qui décident vraiment

1. **R@5 ≥ 80 % et mAP ≥ 0,50** sur les 20 requêtes de test.
2. **segments temporels exploitables** (vignette, vidéo, timestamp, lecteur) et
   **≤ 15 % de doublons**.
3. **1 h indexée en ≤ 5 min, requête < 1 s, VRAM ≤ 3,5 Go**.
4. **100 % local, zéro reconnaissance faciale, démo reproductible en une commande**.

## 8. Livrables

| # | Livrable |
|---|---|
| D1 | CLI `findme index / search / bench` |
| D2 | Interface web locale sobre et moderne (recherche, résultats, lecteur au timestamp) |
| D3 | Jeu de requêtes annoté (dev + test) + script d'évaluation |
| D4 | Corpus de démo libre de droit, crédité |
| D5 | `README.md` public, `TECHNICAL.md`, tests, CI |
| D6 | Tableau de résultats mesurés + démo qui tourne |

## 9. Phases

| Phase | Contenu | Porte de sortie |
|---|---|---|
| **P0** | Corpus + 40 requêtes annotées + baselines chiffrées (image entière, CLIP) | cibles verrouillées |
| **P1** | Indexation (détection + crops + suivi + SigLIP 2) + `search` CLI | R@5 et latence mesurées |
| **P2** | Interface web locale + lecteur au timestamp + filtres | démo utilisable |
| **P3** | Améliorations mesurées au bench (frame entière, hybride, échantillonnage) + tests/CI | métriques tenues |
| **P4** | Empaquetage : docs, crédits, README | tous les livrables |

## 10. Décisions verrouillées

- Nom : `find-me` (dépôt), paquet Python `findme`.
- Détection + crops, pas de SAM 3 en v1, pas de ReID, pas de visage.
- Indexer les crops d'objets **et** la frame entière.
- Tracker IoU maison.
- Interface : CLI + page web locale (sobre et moderne), effort dédié.
- Licence du code : MIT. Documentation en français.
