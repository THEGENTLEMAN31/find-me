#!/usr/bin/env python3
"""Captures reproductibles de l'interface Find-me (desktop + mobile).

Prérequis : serveur local déjà démarré (par ex. `python -m findme.cli serve`),
index construit, Playwright Python + Chromium disponibles côté système.

Usage :
    python3 scripts/capture_screenshots.py --base-url http://127.0.0.1:8765 \
        --out-dir docs/screenshots

Produit les captures 01…09 utilisées par le README et DESIGN.md. Le script
échoue si une requête quitte l'origine locale, si la console signale une erreur
ou si les invariants clés (focus, inert, lecteur vidéo, bannière de confiance)
ne sont plus vérifiés.

Scénario lié au corpus/index v2 scellé : les requêtes d'exemple, la négative de
calibration (`une girafe sur un toit enneigé`) et le lien profond vidéo
(`seg=3589`, train 0:20) sont des constantes de démonstration ; toute divergence
d'index fait échouer les assertions plutôt que de produire une capture fausse.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from urllib.parse import urlparse


def detect_browsers_path() -> str | None:
    env = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if env:
        return env
    candidate = Path("/mnt/data/work/pw-browsers")
    if any(candidate.glob("chromium-*")):
        return str(candidate)
    return None


def run_capture(base_url: str, out_dir: Path) -> None:
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", detect_browsers_path() or "")
    if not os.environ.get("PLAYWRIGHT_BROWSERS_PATH"):
        os.environ.pop("PLAYWRIGHT_BROWSERS_PATH", None)
    from playwright.sync_api import sync_playwright

    base = base_url.rstrip("/")
    origin = f"{urlparse(base).scheme}://{urlparse(base).netloc}"
    out_dir.mkdir(parents=True, exist_ok=True)
    issues: list[str] = []
    external: list[str] = []

    def watch(page) -> None:
        page.on(
            "console",
            lambda m: issues.append(f"console {m.type}: {m.text}")
            if m.type in ("error", "warning")
            else None,
        )
        page.on("pageerror", lambda e: issues.append(f"pageerror: {e}"))
        page.on(
            "request",
            lambda r: external.append(r.url)
            if not r.url.startswith(origin) and not r.url.startswith("data:")
            else None,
        )

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(
            viewport={"width": 1440, "height": 1000}, device_scale_factor=1, locale="fr-FR"
        )
        page = ctx.new_page()
        watch(page)

        # 01 — accueil
        page.goto(base + "/", wait_until="networkidle")
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(400)
        assert page.title().startswith("Find-me")
        page.screenshot(path=str(out_dir / "01-accueil.png"))

        # clavier : "/" focus le champ
        page.keyboard.press("/")
        assert page.evaluate("document.activeElement && document.activeElement.id") == "q"

        # 02 — résultats sur un exemple cliquable
        page.get_by_role("button", name="un tramway rouge").click()
        page.wait_for_selector(".result-card")
        page.wait_for_timeout(500)
        assert "q=un+tramway+rouge" in page.url or "q=un%20tramway%20rouge" in page.url
        assert page.url.startswith(base + "/")
        page.screenshot(path=str(out_dir / "02-resultats.png"))

        # facette + filtre + reset (URL partageable)
        page.locator(".facet-chip").first.click()
        page.wait_for_timeout(350)
        assert "label=" in page.url, page.url
        page.get_by_role("button", name="Réinitialiser").click()
        page.wait_for_timeout(350)
        assert "label=" not in page.url

        # 03 — modale image avec boîtes
        page.goto(base + "/?q=un+parapluie+rouge+avec+un+chat+tigr%C3%A9+dessous&top=24", wait_until="networkidle")
        page.wait_for_selector(".result-card")
        page.locator(".result-card").first.click()
        page.wait_for_selector("[role=dialog]")
        page.wait_for_timeout(900)
        assert page.locator("#page").get_attribute("inert") is not None
        assert page.locator("[role=dialog] svg.box-overlay").count() == 1
        assert page.locator(".box-list .box-row").count() >= 1
        page.screenshot(path=str(out_dir / "03-modale-image.png"))

        # clavier : échap, focus restauré
        page.keyboard.press("Escape")
        page.wait_for_timeout(300)
        assert page.locator("[role=dialog]").count() == 0
        assert page.locator("#page").get_attribute("inert") is None
        assert page.evaluate(
            "document.activeElement && document.activeElement.className.includes('result-card')"
        )

        # 04 — modale vidéo avec overlay, seek t_best (seg=3589, requête réelle)
        page.goto(
            base + "/?q=un+train+qui+traverse+un+passage+%C3%A0+niveau&top=24&seg=3589",
            wait_until="networkidle",
        )
        page.wait_for_selector(".result-card")
        page.wait_for_selector("[role=dialog]")
        page.wait_for_selector("[role=dialog] video")
        page.wait_for_function(
            "document.querySelector('[role=dialog] video').readyState >= 1", timeout=15000
        )
        page.wait_for_timeout(1500)
        t = page.evaluate("document.querySelector('[role=dialog] video').currentTime")
        assert 15 < t < 25, t
        assert (
            page.locator(".box-list .box-row").count() >= 1
            or page.locator(".inspector-empty").count() == 1
        )
        page.screenshot(path=str(out_dir / "04-modale-video.png"))

        # navigation précédent/suivant au clavier
        page.keyboard.press("ArrowRight")
        page.wait_for_timeout(750)
        assert "seg=" in page.url
        page.keyboard.press("Escape")
        page.wait_for_timeout(250)

        # 05 — état vide
        page.goto(base + "/?q=un+chien&space=frame&label=dog", wait_until="networkidle")
        page.wait_for_selector(".state-panel")
        page.wait_for_timeout(400)
        page.screenshot(path=str(out_dir / "05-etat-vide.png"))

        # 09 — indice de confiance doux sur requête négative
        page.goto(base + "/?q=une+girafe+sur+un+toit+enneig%C3%A9", wait_until="networkidle")
        page.wait_for_selector(".confidence-banner")
        page.wait_for_selector(".result-card")
        page.wait_for_timeout(400)
        banner = page.evaluate(
            "() => ({ title: document.querySelector('.confidence-title')?.textContent, "
            "role: document.querySelector('.confidence-banner')?.getAttribute('role') })"
        )
        assert banner["role"] == "status" and "ténue" in (banner["title"] or "").lower(), banner
        page.screenshot(path=str(out_dir / "09-confiance-faible.png"))
        ctx.close()

        # 06–08 — mobile 390×844
        ctx = browser.new_context(
            viewport={"width": 390, "height": 844},
            device_scale_factor=1,
            is_mobile=True,
            has_touch=True,
            locale="fr-FR",
        )
        page = ctx.new_page()
        watch(page)
        page.goto(base + "/", wait_until="networkidle")
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(400)
        page.screenshot(path=str(out_dir / "06-mobile.png"))

        page.goto(base + "/?q=un+tramway+rouge&top=12", wait_until="networkidle")
        page.wait_for_selector(".result-card")
        page.wait_for_timeout(500)
        page.screenshot(path=str(out_dir / "07-mobile-resultats.png"))

        page.locator(".result-card").first.click()
        page.wait_for_selector("[role=dialog]")
        page.wait_for_timeout(900)
        page.screenshot(path=str(out_dir / "08-mobile-modale.png"))
        ctx.close()
        browser.close()

    print("ISSUES:", issues)
    print("EXTERNAL:", external)
    assert not issues, issues
    assert not external, external
    print("OK screenshots", sorted(p.name for p in out_dir.glob("*.png")))


def main() -> int:
    parser = argparse.ArgumentParser(description="Captures reproductibles de l'interface Find-me.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8765", help="Serveur Find-me en cours d'exécution.")
    parser.add_argument("--out-dir", default="docs/screenshots", help="Dossier de sortie des captures.")
    args = parser.parse_args()
    run_capture(args.base_url, Path(args.out_dir))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
