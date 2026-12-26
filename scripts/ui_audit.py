#!/usr/bin/env python3
"""Audit visuel et accessibilité de l'interface Find-me avec Playwright.

Prérequis : serveur local déjà démarré (par ex. `python -m findme.cli serve`),
index construit, et Playwright Python avec Chromium disponibles côté système.

Usage :
    python3 scripts/ui_audit.py --base-url http://127.0.0.1:8765

Ce script vérifie, sans dépendance à une marque (la requête positive vient du
premier exemple de la page ; la requête négative de calibration
`une girafe sur un toit enneigé` est une constante du corpus v2 scellé) :
  - chargement des polices locales, 0 erreur console, 0 requête hors origine ;
  - clavier : raccourci `/`, recherche Entrée, ouverture de la visionneuse,
    piège de focus (Tab / Maj+Tab), Échap + restauration du focus, flèches ←/→ ;
  - focus visible (outline calculé) sur les contrôles atteints au clavier ;
  - contrastes WCAG de tous les nœuds textuels visibles (accueil, résultats, modale) ;
  - `prefers-reduced-motion: reduce` (animations/transitions neutralisées, scroll auto) ;
  - responsive 390×844 : aucun débordement horizontal, grille 2 colonnes, modale plein écran ;
  - captures desktop/mobile dans le dossier de sortie (par défaut `out/ui-audit/`).

Sortie : rapport JSON sur stdout, code 0 si tout passe, 1 sinon.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlparse


def detect_browsers_path() -> str | None:
    env = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if env:
        return env
    candidate = Path("/mnt/data/work/pw-browsers")
    if any(candidate.glob("chromium-*")):
        return str(candidate)
    return None


CONTRAST_JS = r"""
() => {
  const lum = ([r, g, b]) => {
    const f = (v) => { v /= 255; return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
  };
  const parse = (s) => {
    const m = s.match(/rgba?\((\d+),?\s*(\d+),?\s*(\d+)(?:,?\s*([\d.]+))?\)/);
    return m ? [+m[1], +m[2], +m[3], m[4] === undefined ? 1 : +m[4]] : null;
  };
  const blend = (fg, bg) => {
    const a = fg[3];
    return [fg[0] * a + bg[0] * (1 - a), fg[1] * a + bg[1] * (1 - a), fg[2] * a + bg[2] * (1 - a), 1];
  };
  const bgOf = (el) => {
    const layers = [];
    let node = el;
    while (node && node.nodeType === 1) {
      const c = parse(getComputedStyle(node).backgroundColor);
      if (c && c[3] > 0) { layers.push(c); if (c[3] === 1) break; }
      node = node.parentElement;
    }
    let bg = [11, 17, 15, 1];
    for (let i = layers.length - 1; i >= 0; i--) bg = blend(layers[i], bg);
    return bg;
  };
  const bad = [];
  let checked = 0;
  for (const el of document.querySelectorAll('body *')) {
    if (!(el instanceof HTMLElement)) continue;
    if (!el.innerText || !el.innerText.trim()) continue;
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden' || +cs.opacity === 0) continue;
    if (el.closest('.sr-only') || el.closest('.skip-link') || el.closest('.clipboard-proxy')) continue;
    const rect = el.getBoundingClientRect();
    if (rect.width < 2 || rect.height < 2) continue;
    const fg0 = parse(cs.color);
    if (!fg0) continue;
    const bg = bgOf(el);
    const fg = fg0[3] < 1 ? blend(fg0, bg) : fg0;
    const l1 = lum(fg), l2 = lum(bg);
    const ratio = (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
    const size = parseFloat(cs.fontSize);
    const weight = parseInt(cs.fontWeight, 10) || 400;
    const large = size >= 24 || (size >= 18.66 && weight >= 700);
    const min = large ? 3 : 4.5;
    checked += 1;
    if (ratio + 0.01 < min) {
      bad.push({
        tag: el.tagName,
        cls: String(el.className).slice(0, 40),
        text: el.innerText.trim().slice(0, 50),
        ratio: +ratio.toFixed(2),
        min,
      });
    }
  }
  return { checked, badCount: bad.length, bad: bad.slice(0, 20) };
}
"""


def run_audit(base_url: str, out_dir: Path) -> dict[str, Any]:
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", detect_browsers_path() or "")
    if not os.environ.get("PLAYWRIGHT_BROWSERS_PATH"):
        os.environ.pop("PLAYWRIGHT_BROWSERS_PATH", None)
    from playwright.sync_api import sync_playwright

    base = base_url.rstrip("/")
    origin = f"{urlparse(base).scheme}://{urlparse(base).netloc}"
    out_dir.mkdir(parents=True, exist_ok=True)

    checks: dict[str, bool] = {}
    details: dict[str, Any] = {}
    console_errors: list[str] = []
    page_errors: list[str] = []
    external_requests: list[str] = []

    def check(name: str, ok: bool, info: Any = None) -> None:
        checks[name] = bool(ok)
        if info is not None:
            details[name] = info

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 900}, locale="fr-FR")
        page = context.new_page()
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: page_errors.append(str(e)))
        page.on(
            "request",
            lambda r: external_requests.append(r.url)
            if not r.url.startswith(origin) and not r.url.startswith("data:") and not r.url.startswith("blob:")
            else None,
        )

        # --- Accueil ---------------------------------------------------------
        page.goto(base + "/", wait_until="networkidle")
        page.evaluate("() => document.fonts.ready")
        home = page.evaluate(
            """() => ({
              title: document.title,
              fonts: document.fonts.status,
              displays: ['Bricolage Grotesque', 'Instrument Sans', 'IBM Plex Mono']
                .map(f => [f, document.fonts.check('16px "' + f + '"')]),
              h1: document.querySelector('h1')?.innerText || '',
              overflow: document.documentElement.scrollWidth > window.innerWidth,
              example: document.querySelector('.example-chip')?.innerText || '',
            })"""
        )
        details["home"] = home
        check("home_title", "Find-me" in home["title"], home["title"])
        check("home_fonts_local_loaded", home["fonts"] == "loaded" and all(ok for _, ok in home["displays"]), home["displays"])
        check("home_h1", bool(home["h1"].strip()), home["h1"])
        check("home_no_overflow", not home["overflow"])
        page.screenshot(path=str(out_dir / "desktop-home.png"), full_page=False)

        contrast_home = page.evaluate(CONTRAST_JS)
        details["contrast_home"] = contrast_home
        check("contrast_home", contrast_home["badCount"] == 0, contrast_home)

        # --- Clavier : `/` puis recherche -----------------------------------
        query = home["example"] or page.locator(".example-chip").first.inner_text()
        page.evaluate("() => { document.activeElement?.blur(); }")
        page.keyboard.press("/")
        shortcut_focus = page.evaluate("() => ({ id: document.activeElement?.id, tag: document.activeElement?.tagName })")
        check("shortcut_slash_focus", shortcut_focus.get("id") == "q", shortcut_focus)
        page.keyboard.type(query)
        page.keyboard.press("Enter")
        page.wait_for_selector(".result-card", timeout=30000)
        results_url = page.url
        results = page.evaluate(
            """() => ({
              cards: document.querySelectorAll('.result-card').length,
              query: new URLSearchParams(location.search).get('q'),
              ariaLive: document.querySelector('[aria-live]')?.textContent || '',
              cardFocusable: document.querySelector('.result-card')?.tagName === 'BUTTON',
              firstCardOutline: (() => {
                const c = document.querySelector('.result-card');
                if (!c) return null;
                c.focus();
                const cs = getComputedStyle(c);
                return { style: cs.outlineStyle, width: cs.outlineWidth, offset: cs.outlineOffset };
              })(),
            })"""
        )
        details["results"] = results
        check("search_results", results["cards"] > 0 and results["query"] == query, {"cards": results["cards"], "query": results["query"]})
        check("search_live_region", bool(results["ariaLive"].strip()), results["ariaLive"][:120])
        check("card_keyboard_focus", results["cardFocusable"] and results["firstCardOutline"]["style"] == "solid" and results["firstCardOutline"]["width"] == "2px", results["firstCardOutline"])
        page.screenshot(path=str(out_dir / "desktop-results.png"), full_page=False)

        contrast_results = page.evaluate(CONTRAST_JS)
        details["contrast_results"] = contrast_results
        check("contrast_results", contrast_results["badCount"] == 0, contrast_results)

        # --- Modale : ouverture clavier, piège de focus, flèches, Échap -----
        page.locator(".result-card").first.focus()
        page.keyboard.press("Enter")
        page.wait_for_selector('[role="dialog"]', timeout=10000)
        page.wait_for_timeout(250)
        opened = page.evaluate(
            """() => ({
              ariaModal: document.querySelector('[role="dialog"]')?.getAttribute('aria-modal'),
              inert: document.getElementById('page')?.hasAttribute('inert'),
              bodyModal: document.body.classList.contains('modal-open'),
              activeLabel: document.activeElement?.getAttribute('aria-label') || document.activeElement?.innerText?.trim().slice(0, 40),
              counter: document.querySelector('.viewer-counter')?.textContent || '',
            })"""
        )
        details["modal_open"] = opened
        check("modal_open_focus", opened["ariaModal"] == "true" and opened["inert"] and opened["bodyModal"], opened)

        page.keyboard.press("Shift+Tab")
        shift_tab = page.evaluate("() => { const a = document.activeElement; return { inDialog: !!a.closest('[role=\"dialog\"]'), label: a.getAttribute('aria-label') || a.innerText?.trim().slice(0, 40), outline: getComputedStyle(a).outlineStyle }; }")
        page.keyboard.press("Tab")
        tab_wrap = page.evaluate("() => { const a = document.activeElement; return { inDialog: !!a.closest('[role=\"dialog\"]'), label: a.getAttribute('aria-label') || a.innerText?.trim().slice(0, 40), outline: getComputedStyle(a).outlineStyle }; }")
        details["focus_trap"] = {"shift_tab": shift_tab, "tab_wrap": tab_wrap}
        check("modal_focus_trap", shift_tab["inDialog"] and tab_wrap["inDialog"] and shift_tab["outline"] == "solid" and tab_wrap["outline"] == "solid", details["focus_trap"])

        contrast_modal = page.evaluate(CONTRAST_JS)
        details["contrast_modal"] = contrast_modal
        check("contrast_modal", contrast_modal["badCount"] == 0, contrast_modal)
        page.screenshot(path=str(out_dir / "desktop-modal.png"), full_page=False)

        counter_before = page.locator(".viewer-counter").inner_text()
        page.keyboard.press("ArrowRight")
        page.wait_for_timeout(350)
        counter_after = page.locator(".viewer-counter").inner_text()
        url_after_arrow = page.url
        check("modal_arrow_navigation", counter_before != counter_after and "seg=" in url_after_arrow, {"before": counter_before, "after": counter_after, "url": url_after_arrow})

        page.keyboard.press("Escape")
        page.wait_for_timeout(350)
        closed = page.evaluate(
            """() => ({
              dialog: !!document.querySelector('[role="dialog"]'),
              inert: document.getElementById('page')?.hasAttribute('inert'),
              activeClass: document.activeElement?.className || '',
              activeTag: document.activeElement?.tagName || '',
              segInUrl: new URLSearchParams(location.search).has('seg'),
            })"""
        )
        details["modal_closed"] = closed
        check("modal_escape_restore_focus", not closed["dialog"] and not closed["inert"] and "result-card" in closed["activeClass"], closed)

        # --- Indice de confiance doux (requête négative) ---------------------
        low_url = base + "/?q=" + quote("une girafe sur un toit enneigé")
        page.goto(low_url, wait_until="networkidle")
        page.wait_for_selector(".confidence-banner", timeout=30000)
        low_confidence = page.evaluate(
            """() => {
              const b = document.querySelector('.confidence-banner');
              return {
                role: b?.getAttribute('role') || '',
                title: b?.querySelector('.confidence-title')?.textContent || '',
                text: b?.innerText || '',
                visible: !!b && b.getBoundingClientRect().height > 0,
                cards: document.querySelectorAll('.result-card').length,
              };
            }"""
        )
        details["low_confidence"] = low_confidence
        check(
            "low_confidence_banner",
            low_confidence["visible"] and low_confidence["role"] == "status" and "ténue" in low_confidence["title"].lower() and low_confidence["cards"] > 0,
            low_confidence,
        )
        contrast_low = page.evaluate(CONTRAST_JS)
        details["contrast_low_confidence"] = contrast_low
        check("contrast_low_confidence", contrast_low["badCount"] == 0, contrast_low)
        page.screenshot(path=str(out_dir / "desktop-low-confidence.png"), full_page=False)

        # --- Mouvement réduit ------------------------------------------------
        page.emulate_media(reduced_motion="reduce")
        reduced = page.evaluate(
            """() => {
              const all = Array.from(document.querySelectorAll('body *'));
              let maxAnim = 0, maxTrans = 0;
              for (const el of all) {
                const cs = getComputedStyle(el);
                for (const v of cs.animationDuration.split(',')) {
                  const n = parseFloat(v);
                  if (Number.isFinite(n)) maxAnim = Math.max(maxAnim, n);
                }
                for (const v of cs.transitionDuration.split(',')) {
                  const n = parseFloat(v);
                  if (Number.isFinite(n)) maxTrans = Math.max(maxTrans, n);
                }
              }
              return {
                matches: matchMedia('(prefers-reduced-motion: reduce)').matches,
                scrollBehavior: getComputedStyle(document.documentElement).scrollBehavior,
                maxAnimationDuration: maxAnim,
                maxTransitionDuration: maxTrans,
              };
            }"""
        )
        details["reduced_motion"] = reduced
        check(
            "reduced_motion",
            reduced["matches"] and reduced["scrollBehavior"] == "auto" and reduced["maxAnimationDuration"] <= 0.001 and reduced["maxTransitionDuration"] <= 0.001,
            reduced,
        )
        page.emulate_media(reduced_motion="no-preference")

        # --- Mobile 390×844 --------------------------------------------------
        page.set_viewport_size({"width": 390, "height": 844})
        page.goto(base + "/", wait_until="networkidle")
        page.evaluate("() => document.fonts.ready")
        mobile_home = page.evaluate(
            """() => ({
              vw: window.innerWidth,
              scrollW: document.documentElement.scrollWidth,
              overflow: document.documentElement.scrollWidth > window.innerWidth,
            })"""
        )
        details["mobile_home"] = mobile_home
        check("mobile_home_no_overflow", not mobile_home["overflow"], mobile_home)
        page.screenshot(path=str(out_dir / "mobile-home.png"), full_page=False)

        results_path = urlparse(results_url).path + "?" + urlparse(results_url).query
        page.goto(base + results_path, wait_until="networkidle")
        page.wait_for_selector(".result-card", timeout=30000)
        mobile_results = page.evaluate(
            """() => {
              const grid = document.querySelector('.grid');
              return {
                vw: window.innerWidth,
                scrollW: document.documentElement.scrollWidth,
                overflow: document.documentElement.scrollWidth > window.innerWidth,
                cols: grid ? getComputedStyle(grid).gridTemplateColumns.split(' ').length : 0,
                cards: document.querySelectorAll('.result-card').length,
              };
            }"""
        )
        details["mobile_results"] = mobile_results
        check("mobile_results_2_cols_no_overflow", not mobile_results["overflow"] and mobile_results["cols"] >= 2 and mobile_results["cards"] > 0, mobile_results)
        page.screenshot(path=str(out_dir / "mobile-results.png"), full_page=False)

        page.locator(".result-card").first.click()
        page.wait_for_selector('[role="dialog"]', timeout=10000)
        page.wait_for_timeout(250)
        mobile_modal = page.evaluate(
            """() => {
              const v = document.querySelector('.viewer');
              return {
                vw: window.innerWidth,
                scrollW: document.documentElement.scrollWidth,
                overflow: document.documentElement.scrollWidth > window.innerWidth,
                viewerWidth: Math.round(v?.getBoundingClientRect().width || 0),
                dialog: !!document.querySelector('[role="dialog"]'),
              };
            }"""
        )
        details["mobile_modal"] = mobile_modal
        check("mobile_modal_fullscreen_no_overflow", not mobile_modal["overflow"] and mobile_modal["dialog"] and mobile_modal["viewerWidth"] == 390, mobile_modal)
        page.screenshot(path=str(out_dir / "mobile-modal.png"), full_page=False)

        # --- Console, erreurs, réseau ---------------------------------------
        details["console_errors"] = console_errors
        details["page_errors"] = page_errors
        details["external_requests"] = external_requests
        check("console_no_errors", len(console_errors) == 0 and len(page_errors) == 0, {"console": console_errors[:5], "page": page_errors[:5]})
        check("network_same_origin_only", len(external_requests) == 0, external_requests[:5])

        browser.close()

    return {
        "ok": all(checks.values()),
        "base_url": base,
        "screenshots_dir": str(out_dir),
        "checks": checks,
        "details": details,
        "summary": {"passed": sum(checks.values()), "total": len(checks)},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit visuel et accessibilité Find-me (Playwright).")
    parser.add_argument("--base-url", default="http://127.0.0.1:8765", help="Serveur Find-me en cours d'exécution.")
    parser.add_argument("--out-dir", default="out/ui-audit", help="Dossier des captures de contrôle.")
    parser.add_argument("--json", action="store_true", help="Sortie JSON complète uniquement.")
    args = parser.parse_args()

    try:
        report = run_audit(args.base_url, Path(args.out_dir))
    except Exception as exc:  # pragma: no cover - erreur d'environnement
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        return 2

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for name, ok in report["checks"].items():
            print(f"  {'PASS' if ok else 'FAIL'}  {name}")
        print(f"\nRésultat : {report['summary']['passed']}/{report['summary']['total']} contrôles PASS — captures dans {report['screenshots_dir']}")
        if not report["ok"]:
            failed = {k: v for k, v in report["details"].items() if not report["checks"].get(k, True)}
            print(json.dumps(failed, ensure_ascii=False, indent=2), file=sys.stderr)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
