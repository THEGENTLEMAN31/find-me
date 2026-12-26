#!/usr/bin/env python3
"""Génère docs/CREDITS.md et docs/CREDITS.json depuis benchmark/v2/corpus_manifest.json."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
manifest = json.loads((ROOT / "benchmark/v2/corpus_manifest.json").read_text())

LICENSE_URLS = {
    "CC0": "https://creativecommons.org/publicdomain/zero/1.0/",
    "Public domain": "https://creativecommons.org/publicdomain/mark/1.0/",
    "CC BY 4.0": "https://creativecommons.org/licenses/by/4.0/",
    "CC BY 3.0": "https://creativecommons.org/licenses/by/3.0/",
    "CC BY 2.5": "https://creativecommons.org/licenses/by/2.5/",
    "CC BY 2.0": "https://creativecommons.org/licenses/by/2.0/",
    "CC BY-SA 4.0": "https://creativecommons.org/licenses/by-sa/4.0/",
    "CC BY-SA 3.0": "https://creativecommons.org/licenses/by-sa/3.0/",
    "CC BY-SA 2.0": "https://creativecommons.org/licenses/by-sa/2.0/",
}


def cell(text) -> str:
    s = str(text or "—").replace("|", "\\|").replace("\n", " ")
    return " ".join(s.split())[:160]


def md_link(title: str, url: str) -> str:
    title = " ".join(str(title).replace("File:", "").split())
    return f"[{cell(title)}]({url})"


def main() -> None:
    images = [m for m in manifest if m["kind"] == "image"]
    videos = [m for m in manifest if m["kind"] == "video"]
    credits = []
    lines = [
        "# Crédits du corpus Find-me v2",
        "",
        "Corpus de démonstration local : **{n} fichiers** ({ni} images, {nv} vidéos, "
        "{dur:.2f} h de vidéo), tous issus de **Wikimedia Commons** et sous licence "
        "libre. Le manifeste exact (titre, page source, auteur, licence, URL de "
        "téléchargement, taille, empreinte SHA-256) est "
        "[`benchmark/v2/corpus_manifest.json`](../benchmark/v2/corpus_manifest.json).".format(
            n=len(manifest), ni=len(images), nv=len(videos),
            dur=sum(v.get("duration_s", 0) for v in videos) / 3600),
        "",
        "> Find-me n'héberge ni ne rediffuse ces œuvres : le corpus est téléchargé "
        "localement à la demande par `scripts/fetch_corpus_v2.py` pour la démo et "
        "l'évaluation. Chaque œuvre reste soumise à sa licence ; les licences "
        "CC BY et CC BY-SA exigent l'attribution et, pour CC BY-SA, le partage à "
        "l'identique des adaptations. Les crédits ci-dessous sont reproduits dans "
        "l'interface locale (panneau Crédits) et dans ce fichier.",
        "",
        "## Images ({})".format(len(images)),
        "",
        "| Fichier | Œuvre | Auteur / crédit | Licence |",
        "|---|---|---|---|",
    ]
    for m in images:
        lic = m["license"]
        lic_txt = f"[{lic}]({LICENSE_URLS[lic]})" if lic in LICENSE_URLS else lic
        lines.append(f"| `{m['file']}` | {md_link(m['title'], m['page'])} | "
                     f"{cell(m['artist'])} | {lic_txt} |")
        credits.append({k: m[k] for k in ("file", "title", "page", "artist",
                                          "license", "download_url", "original_url")})
    lines += [
        "",
        "## Vidéos ({})".format(len(videos)),
        "",
        "| Fichier | Œuvre | Auteur / crédit | Licence | Durée |",
        "|---|---|---|---|---|",
    ]
    for m in videos:
        lic = m["license"]
        lic_txt = f"[{lic}]({LICENSE_URLS[lic]})" if lic in LICENSE_URLS else lic
        lines.append(f"| `{m['file']}` | {md_link(m['title'], m['page'])} | "
                     f"{cell(m['artist'])} | {lic_txt} | {m.get('duration_s', 0):.0f} s |")
        credits.append({k: m[k] for k in ("file", "title", "page", "artist",
                                          "license", "download_url", "duration_s")})
    lines += [
        "",
        "## Remarques de licence",
        "",
        "- Les œuvres CC BY / CC BY-SA sont créditées avec leur auteur déclaré sur "
        "Commons ; certaines valeurs d'auteur proviennent de gabarits Commons et "
        "sont reproduites telles quelles dans le manifeste.",
        "- Aucune image ni vidéo du corpus n'est générée par IA ; aucune "
        "reconnaissance faciale, aucun suivi de personne (ReID) n'est effectué.",
        "- Le code de Find-me est sous licence MIT (voir [`LICENSE`](../LICENSE)) ; "
        "les œuvres du corpus conservent leur licence propre.",
        "",
    ]
    (ROOT / "docs/CREDITS.md").write_text("\n".join(lines))
    (ROOT / "docs/CREDITS.json").write_text(json.dumps(credits, ensure_ascii=False, indent=1))
    print(f"CREDITS.md: {len(images)} images, {len(videos)} vidéos")


if __name__ == "__main__":
    main()
