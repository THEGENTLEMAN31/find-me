"""Télécharge le corpus de démo Find-me depuis Wikimedia Commons.

    ./.venv/bin/python scripts/fetch_corpus.py
    ./.venv/bin/python scripts/fetch_corpus.py --images-only --images 300

Les fichiers sont enregistrés dans corpus/videos et corpus/images avec un
manifeste JSON (titre, page, licence, auteur). Aucune image n'est utilisée
hors de ce corpus de démonstration, crédité dans docs/CREDITS.md.
"""
import argparse
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "corpus"
UA = {"User-Agent": "findme-demo/1.0 (local semantic search demo)"}

VIDEO_TITLES = [
    "File:Kobuleti2025ispani-walking.webm",
    "File:Pasejo en Hong Kong Island (2014).webm",
    "File:Pyrkon 2026 - ambient flow of people 1.webm",
    "File:Calle Preciados Madrid.ogv",
    "File:Calle preciados.ogv",
    "File:Shibuya Crossing.ogv",
    "File:Shibuya Scramble Crossing.ogv",
    "File:2019-10-04 Veritas RS on Classic-car.webm",
    "File:2025-02-05 Retromobile Abarth 208 Boano 005.webm",
    "File:20260720 183051 Xuetian Road Level Crossing.webm",
    "File:2013-01-20 neige, Paris 06.ogv",
    "File:Emergency service vehicle in Ljubljana Centre.ogv",
    "File:18. ADAC Stormarn Classic, Luetjensee (P1045374).webm",
    "File:Traffic control in Mexico City.ogv",
]

IMAGE_CATEGORIES = [
    "Category:Red dresses",
    "Category:Automobiles",
    "Category:Streets",
    "Category:Crowds",
    "Category:Dogs",
    "Category:Women wearing dresses",
]


def api(params: dict) -> dict:
    params.update(format="json")
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
        return json.loads(r.read())


def download(url: str, dst: Path) -> bool:
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=180) as r:
            dst.write_bytes(r.read())
        return dst.stat().st_size > 1000
    except Exception as exc:  # noqa: BLE001
        print("  [WARN]", exc)
        return False


def pick_derivative(vi: dict) -> str | None:
    """Choisit un transcode webm ≤ 640 px sinon l'original."""
    best = None
    for d in vi.get("derivatives", []):
        w = d.get("width") or 99999
        if d.get("src", "").endswith(".webm") and w <= 640:
            if best is None or w > (best.get("width") or 0):
                best = d
    return (best or {}).get("src")


def fetch_videos(manifest: list) -> None:
    out = CORPUS / "videos"
    out.mkdir(parents=True, exist_ok=True)
    for i in range(0, len(VIDEO_TITLES), 10):
        out_api = api({"action": "query", "titles": "|".join(VIDEO_TITLES[i:i + 10]),
                       "prop": "videoinfo", "viprop": "url|derivatives|extmetadata|size"})
        for p in out_api.get("query", {}).get("pages", {}).values():
            vi = (p.get("videoinfo") or [{}])[0]
            md = vi.get("extmetadata", {})
            title = p["title"].replace("File:", "")
            name = "".join(c if c.isalnum() or c in " ._-" else "_" for c in title)
            name = name.rsplit(".", 1)[0][:60] + ".webm"
            dst = out / name
            if dst.exists():
                continue
            src = pick_derivative(vi) or vi.get("url")
            if not src:
                continue
            print("vidéo", name)
            if download(src, dst):
                manifest.append({
                    "file": f"videos/{name}", "title": p["title"],
                    "page": vi.get("descriptionurl"),
                    "license": md.get("LicenseShortName", {}).get("value", "?"),
                    "artist": md.get("Artist", {}).get("value", "")[:200],
                    "duration": vi.get("duration"),
                })
                time.sleep(0.3)


def fetch_images(manifest: list, limit: int) -> None:
    out = CORPUS / "images"
    out.mkdir(parents=True, exist_ok=True)
    per_cat = max(limit // len(IMAGE_CATEGORIES), 1)
    seen = set()
    for cat in IMAGE_CATEGORIES:
        try:
            members = api({"action": "query", "list": "categorymembers", "cmtitle": cat,
                           "cmtype": "file", "cmlimit": min(per_cat * 2, 50)})
        except Exception as exc:  # noqa: BLE001
            print("cat erreur", cat, exc)
            continue
        titles = [m["title"] for m in members.get("query", {}).get("categorymembers", [])
                  if m["title"] not in seen]
        for i in range(0, len(titles), 20):
            if len([m for m in manifest if m["file"].startswith("images/")]) >= limit:
                break
            info = api({"action": "query", "titles": "|".join(titles[i:i + 20]),
                        "prop": "imageinfo", "iiprop": "url|extmetadata", "iiurlwidth": 640})
            for p in info.get("query", {}).get("pages", {}).values():
                title = p["title"]
                if title in seen:
                    continue
                ii = (p.get("imageinfo") or [{}])[0]
                md = ii.get("extmetadata", {})
                src = ii.get("thumburl") or ii.get("url")
                if not src:
                    continue
                seen.add(title)
                name = title.replace("File:", "")
                name = "".join(c if c.isalnum() or c in " ._-" else "_" for c in name)
                name = name.rsplit(".", 1)[0][:50] + ".jpg"
                if download(src, out / name):
                    manifest.append({
                        "file": f"images/{name}", "title": title,
                        "page": ii.get("descriptionurl"),
                        "license": md.get("LicenseShortName", {}).get("value", "?"),
                        "artist": md.get("Artist", {}).get("value", "")[:200],
                    })
        time.sleep(0.3)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--images", type=int, default=300)
    ap.add_argument("--videos-only", action="store_true")
    ap.add_argument("--images-only", action="store_true")
    args = ap.parse_args()
    corpus = CORPUS
    corpus.mkdir(parents=True, exist_ok=True)
    mpath = corpus / "manifest.json"
    manifest = json.loads(mpath.read_text()) if mpath.exists() else []
    if not args.images_only:
        fetch_videos(manifest)
    if not args.videos_only:
        fetch_images(manifest, args.images)
    mpath.write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    n_v = sum(1 for m in manifest if m["file"].startswith("videos/"))
    n_i = sum(1 for m in manifest if m["file"].startswith("images/"))
    print(f"[OK] corpus: {n_v} vidéos, {n_i} images -> {corpus}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
