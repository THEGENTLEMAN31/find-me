"""Télécharge le corpus de démo Find-me depuis Wikimedia Commons.

    # corpus v2 exact (recommandé) : 503 images + 78 vidéos, SHA-256 vérifiés
    ./.venv/bin/python scripts/fetch_corpus.py --manifest benchmark/v2/corpus_manifest.json

    # ancien corpus v1 (historique) / sélection par catégories
    ./.venv/bin/python scripts/fetch_corpus.py --manifest benchmark/corpus_manifest.json
    ./.venv/bin/python scripts/fetch_corpus.py --images-only --images 300
    ./.venv/bin/python scripts/fetch_corpus.py --videos-only --sleep 2

Les fichiers sont enregistrés dans corpus/videos et corpus/images avec un
manifeste JSON (titre, page, licence, auteur, URL de téléchargement, SHA-256).
Quand le manifeste fournit `download_url`, le fichier exact est téléchargé et son
SHA-256 vérifié ; sinon l'API Wikimedia est utilisée. Les requêtes API sont
espacées et réessayées avec backoff exponentiel (HTTP 429 Wikimedia). Aucune
image n'est utilisée hors de ce corpus de démonstration, crédité dans
docs/CREDITS.md.
"""
import argparse
import hashlib
import json
import time
import urllib.error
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

SLEEP = 1.0


def _open(url: str, timeout: int = 60) -> bytes:
    """GET avec retries exponentiels sur 429/5xx (API et téléchargements)."""
    last = None
    for attempt in range(6):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code not in (429, 500, 502, 503, 504):
                raise
            retry_after = exc.headers.get("Retry-After") if exc.headers else None
            wait = float(retry_after) if retry_after and retry_after.isdigit() else 2.0 * (2 ** attempt)
        except (urllib.error.URLError, TimeoutError) as exc:
            last = exc
            wait = 2.0 * (2 ** attempt)
        print(f"  [retry {attempt + 1}/6 dans {wait:.0f}s] {last}")
        time.sleep(min(wait, 60))
    raise last  # type: ignore[misc]


def api(params: dict) -> dict:
    params.update(format="json")
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
    time.sleep(SLEEP)
    return json.loads(_open(url, timeout=40))


def download(url: str, dst: Path) -> bool:
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        data = _open(url, timeout=180)
        dst.write_bytes(data)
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


def _save_manifest(manifest: list) -> None:
    """Déduplique par fichier (dernière entrée gagnante) et écrit le manifeste."""
    by_file = {m["file"]: m for m in manifest}
    out = [by_file[k] for k in sorted(by_file)]
    tmp = CORPUS / "manifest.json.tmp"
    tmp.write_text(json.dumps(out, indent=2, ensure_ascii=False))
    tmp.replace(CORPUS / "manifest.json")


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
                _save_manifest(manifest)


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
            try:
                info = api({"action": "query", "titles": "|".join(titles[i:i + 20]),
                            "prop": "imageinfo", "iiprop": "url|extmetadata", "iiurlwidth": 640})
            except Exception as exc:  # noqa: BLE001
                print("info erreur", cat, exc)
                continue
            for p in info.get("query", {}).get("pages", {}).values():
                title = p["title"]
                if title in seen or "missing" in p:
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
                    _save_manifest(manifest)


def _verify_sha256(path: Path, expected: str | None) -> bool:
    if not expected:
        return True
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return digest == expected


def _fetch_via_api(entries: list[dict]) -> tuple[int, int, int]:
    """Repli historique : résout les URL via l'API Wikimedia par lots de 20."""
    by_title = {e.get("title"): e for e in entries}
    normalized = {str(e.get("title", "")).replace("_", " ").casefold(): e
                  for e in entries}
    downloaded = skipped = failed = 0
    groups = [
        ("video", [e for e in entries if e["file"].startswith("videos/")],
         "videoinfo", "url|derivatives|extmetadata"),
        ("image", [e for e in entries if e["file"].startswith("images/")],
         "imageinfo", "url|extmetadata"),
    ]
    for kind, group, prop, infoprop in groups:
        for start in range(0, len(group), 20):
            batch = group[start:start + 20]
            titles = "|".join(e["title"] for e in batch)
            params = {"action": "query", "titles": titles, "prop": prop,
                      "viprop" if kind == "video" else "iiprop": infoprop}
            if kind == "image":
                params["iiurlwidth"] = 640
            try:
                data = api(params)
            except Exception as exc:  # noqa: BLE001
                print(f"[WARN] API {titles[:60]}: {exc}")
                failed += len(batch)
                continue
            for p in data.get("query", {}).get("pages", {}).values():
                if "missing" in p:
                    continue
                entry = by_title.get(p.get("title"))
                if entry is None:
                    entry = normalized.get(str(p.get("title", "")).replace("_", " ").casefold())
                if entry is None:
                    continue
                dst = CORPUS / entry["file"]
                if dst.exists() and dst.stat().st_size > 1000:
                    skipped += 1
                    continue
                if kind == "video":
                    vi = (p.get("videoinfo") or [{}])[0]
                    src = pick_derivative(vi) or vi.get("url")
                else:
                    ii = (p.get("imageinfo") or [{}])[0]
                    src = ii.get("thumburl") or ii.get("url")
                if not src:
                    failed += 1
                    continue
                print(f"{kind} {entry['file']}")
                if download(src, dst) and _verify_sha256(dst, entry.get("sha256")):
                    downloaded += 1
                else:
                    dst.unlink(missing_ok=True)
                    failed += 1
    return downloaded, skipped, failed


def fetch_from_manifest(manifest_file: Path) -> int:
    """Télécharge exactement les fichiers d'un manifeste (SHA-256 vérifié)."""
    entries = json.loads(Path(manifest_file).read_text())
    downloaded = skipped = failed = 0
    need_api: list[dict] = []
    for entry in entries:
        dst = CORPUS / entry["file"]
        if dst.exists() and dst.stat().st_size > 1000:
            if entry.get("sha256") and not _verify_sha256(dst, entry["sha256"]):
                print(f"[WARN] SHA-256 invalide, retéléchargement : {entry['file']}")
            else:
                skipped += 1
                continue
        src = entry.get("download_url")
        if not src:
            need_api.append(entry)
            continue
        print(f"{entry.get('kind', 'media')} {entry['file']}")
        if download(src, dst) and _verify_sha256(dst, entry.get("sha256")):
            downloaded += 1
        else:
            print(f"[WARN] échec ou SHA-256 différent : {entry['file']}")
            dst.unlink(missing_ok=True)
            failed += 1
    if need_api:
        d, s, f = _fetch_via_api(need_api)
        downloaded += d
        skipped += s
        failed += f
    CORPUS.mkdir(parents=True, exist_ok=True)
    (CORPUS / "manifest.json").write_text(
        json.dumps(entries, indent=2, ensure_ascii=False))
    print(f"[OK] manifeste: {downloaded} téléchargés, {skipped} déjà présents, "
          f"{failed} échecs -> {CORPUS}")
    return 0 if failed == 0 else 1


def main() -> int:
    global SLEEP
    ap = argparse.ArgumentParser()
    ap.add_argument("--images", type=int, default=300)
    ap.add_argument("--videos-only", action="store_true")
    ap.add_argument("--images-only", action="store_true")
    ap.add_argument("--manifest", default=None,
                    help="télécharge exactement les fichiers listés dans ce manifeste JSON")
    ap.add_argument("--sleep", type=float, default=1.0,
                    help="pause entre requêtes API (secondes)")
    args = ap.parse_args()
    SLEEP = max(0.0, args.sleep)
    if args.manifest:
        return fetch_from_manifest(Path(args.manifest))
    corpus = CORPUS
    corpus.mkdir(parents=True, exist_ok=True)
    mpath = corpus / "manifest.json"
    manifest = json.loads(mpath.read_text()) if mpath.exists() else []
    # dédoublonne un manifeste historique avant de compléter
    manifest = list({m["file"]: m for m in manifest}.values())
    if not args.images_only:
        fetch_videos(manifest)
    if not args.videos_only:
        fetch_images(manifest, args.images)
    _save_manifest(manifest)
    n_v = sum(1 for m in manifest if m["file"].startswith("videos/"))
    n_i = sum(1 for m in manifest if m["file"].startswith("images/"))
    print(f"[OK] corpus: {n_v} vidéos, {n_i} images -> {corpus}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
