#!/usr/bin/env python3
"""Génère le storyboard 16:9 (1920×1080) du scénario vidéo Find-me.

Les captures d'interface sont prises sur le serveur local en cours
d'exécution (interface réelle, données réelles) puis composées dans des
planches « salle de projection » avec les polices libres auto-hébergées.
Les photos de la planche d'ouverture sont lues dans `corpus/images/`.

Prérequis :
  - serveur lancé : `python -m findme.cli serve --host 127.0.0.1 --port 8765`
  - index construit et corpus présent
  - Playwright Python + Chromium côté système (comme `scripts/ui_audit.py`)

Usage :
    python3 scripts/make_storyboard.py --base-url http://127.0.0.1:8765 \
        --out-dir docs/storyboard

Sortie : 01-titre.png … 09-fermeture.png (1920×1080), à mettre en regard du
scénario détaillé dans `docs/VIDEO-SCENARIO.md`.

Scénario lié au corpus/index v2 scellé : requêtes de démonstration, photos et
liens profonds `seg=…` (train 0:20 = segment 3589, parapluie/chat = segment
1933, négative de calibration) sont des constantes du corpus v2 ; relancer avec
un index différent exige d'adapter ces constantes ou échouera aux attentes.
"""

from __future__ import annotations

import argparse
import base64
import os
import tempfile
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
FONTS_DIR = ROOT / "frontend" / "src" / "assets" / "fonts"
PHOTOS = {
    "tram": ROOT / "corpus" / "images" / "482_tram_wikimedia-commons-jpg.jpg",
    "umbrella": ROOT / "corpus" / "images"
    / "495_umbrella_2020-04-23-18-57-31-a-tabby-cat-and-calico-cat-i.jpg",
    "flowers": ROOT / "corpus" / "images"
    / "210_flowers_228-parades-de-flors-a-la-rambla-d-egara-terrass.jpg",
}
def detect_browsers_path() -> str | None:
    env = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if env:
        return env
    candidate = Path("/mnt/data/work/pw-browsers")
    if any(candidate.glob("chromium-*")):
        return str(candidate)
    return None


def data_uri(path: Path, mime: str) -> str:
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def font_faces() -> str:
    faces = [
        ("Bricolage Grotesque", "bricolage-grotesque-400-800-normal-latin.woff2", "400 800", "normal"),
        ("Instrument Sans", "instrument-sans-400-700-normal-latin.woff2", "400 700", "normal"),
        ("IBM Plex Mono", "ibm-plex-mono-400-normal-latin.woff2", "400", "normal"),
        ("IBM Plex Mono", "ibm-plex-mono-500-normal-latin.woff2", "500", "normal"),
    ]
    out = []
    for family, filename, weight, style in faces:
        uri = data_uri(FONTS_DIR / filename, "font/woff2")
        out.append(
            "@font-face { font-family: '%s'; src: url('%s') format('woff2'); "
            "font-weight: %s; font-style: %s; font-display: block; }"
            % (family, uri, weight, style)
        )
    return "\n".join(out)


BASE_CSS = """
:root {
  --room: #0b110f;
  --room-deep: #070c0a;
  --panel: #111c18;
  --panel-raised: #17251f;
  --paper: #f2ebde;
  --paper-dim: #cfc8b9;
  --muted: #9ba79f;
  --faint: #84918a;
  --amber: #f2b56b;
  --amber-bright: #ffd093;
  --mint: #8fd3bf;
  --line: rgba(242, 235, 222, 0.10);
  --line-strong: rgba(242, 235, 222, 0.20);
  --display: 'Bricolage Grotesque', sans-serif;
  --body: 'Instrument Sans', sans-serif;
  --mono: 'IBM Plex Mono', monospace;
}
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; background: #000; }
body { font-family: var(--body); color: var(--paper); }
.frame {
  position: relative; width: 1920px; height: 1080px; overflow: hidden;
  background:
    radial-gradient(1100px 700px at 88% -8%, rgba(242, 181, 107, 0.14), transparent 62%),
    radial-gradient(900px 620px at -6% 28%, rgba(143, 211, 191, 0.08), transparent 60%),
    var(--room);
}
.perf {
  position: absolute; left: 0; right: 0; height: 12px; opacity: .65;
  background-image: repeating-linear-gradient(90deg, rgba(242,235,222,.26) 0 20px, transparent 20px 44px);
  pointer-events: none;
}
.perf.top { top: 20px; }
.perf.bottom { bottom: 20px; }
.kicker {
  display: flex; align-items: center; gap: 14px; margin: 0;
  font-family: var(--mono); font-size: 17px; font-weight: 500;
  letter-spacing: 0.16em; text-transform: uppercase; color: var(--mint);
}
.kicker::before { content: ''; width: 34px; height: 1px; background: var(--mint); opacity: .8; }
.kicker.amber { color: var(--amber); }
.kicker.amber::before { background: var(--amber); }
.display { font-family: var(--display); font-weight: 700; letter-spacing: -0.035em; line-height: .96; margin: 0; }
.mono { font-family: var(--mono); font-variant-numeric: tabular-nums; }
.brand { display: flex; align-items: center; gap: 14px; }
.brand-mark {
  width: 46px; height: 46px; border: 1px solid rgba(242,181,107,.55); border-radius: 12px;
  display: grid; place-items: center; color: var(--amber); background: rgba(242,181,107,.06);
}
.brand-word { font-family: var(--display); font-weight: 700; font-size: 30px; letter-spacing: -0.03em; }
.brand-dot { color: var(--amber); }
.chip {
  display: inline-flex; align-items: center; gap: 10px; padding: 10px 16px;
  border: 1px solid var(--line); border-radius: 999px; background: rgba(17,28,24,.75);
  font-family: var(--mono); font-size: 16px; color: var(--paper-dim); white-space: nowrap;
}
.chip b { color: var(--amber-bright); font-weight: 500; }
.chip.mint b { color: var(--mint); }
.chip .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--mint); box-shadow: 0 0 0 4px rgba(143,211,191,.12); }

/* --- planches d'interface : écran 1920×900 + bandeau 180 px ---------------- */
.screen { position: absolute; inset: 0 0 180px 0; background: var(--room-deep); overflow: hidden; }
.screen img { width: 100%; height: 100%; object-fit: cover; display: block; }
.screen::after {
  content: ''; position: absolute; inset: auto 0 0 0; height: 110px;
  background: linear-gradient(180deg, transparent, rgba(7,12,10,.72));
  pointer-events: none;
}
.frame-tag {
  position: absolute; top: 34px; left: 44px; z-index: 2; display: flex; gap: 9px; align-items: center;
  padding: 7px 13px; border-radius: 999px; background: rgba(7,12,10,.78);
  border: 1px solid rgba(242,235,222,.14); backdrop-filter: blur(8px);
  font-family: var(--mono); font-size: 13px; letter-spacing: .12em; color: var(--paper-dim);
}
.frame-tag i { width: 7px; height: 7px; border-radius: 50%; background: var(--amber); }
.caption {
  position: absolute; left: 0; right: 0; bottom: 0; height: 180px; z-index: 2;
  display: flex; align-items: center; gap: 40px; padding: 0 76px;
  background: linear-gradient(180deg, #0c1411 0%, #070c0a 100%);
  border-top: 1px solid rgba(242,181,107,.28);
}
.caption::before {
  content: ''; position: absolute; top: -1px; left: 0; width: 210px; height: 1px; background: var(--amber);
}
.caption .num {
  flex: 0 0 auto; width: 158px; font-family: var(--mono); font-size: 22px;
  letter-spacing: .14em; color: var(--amber);
}
.caption .num small { display: block; margin-top: 7px; font-size: 13px; color: var(--faint); letter-spacing: .16em; }
.caption .copy { flex: 1 1 auto; min-width: 0; }
.caption h2 {
  margin: 0 0 7px; font-family: var(--display); font-size: 38px; font-weight: 650;
  letter-spacing: -0.025em; line-height: 1.08; color: var(--paper);
}
.caption p { margin: 0; font-size: 21px; line-height: 1.4; color: var(--muted); }
.caption .meta {
  flex: 0 0 auto; text-align: right; font-family: var(--mono); font-size: 16px;
  line-height: 1.7; color: var(--mint); letter-spacing: .02em;
}
.caption .meta span { display: block; color: var(--faint); font-size: 13px; letter-spacing: .12em; }

/* --- 01 titre -------------------------------------------------------------- */
.title-grid {
  position: absolute; inset: 96px 100px 96px 104px; display: grid;
  grid-template-columns: 1.02fr 0.98fr; gap: 64px; align-items: center;
}
.title-top { position: absolute; top: 62px; left: 104px; right: 100px; display: flex; justify-content: space-between; align-items: center; z-index: 3; }
.title-top .stamp { font-family: var(--mono); font-size: 15px; letter-spacing: .15em; color: var(--faint); text-transform: uppercase; }
.title-copy .kicker { margin-bottom: 34px; }
.title-copy h1 { font-size: 150px; line-height: .88; letter-spacing: -0.045em; }
.title-copy h1 .amber { color: var(--amber); display: block; }
.title-copy h1 .light { color: var(--paper); display: block; }
.title-lede { margin: 38px 0 30px; max-width: 680px; font-size: 26px; line-height: 1.42; color: var(--paper-dim); }
.title-chips { display: flex; flex-wrap: wrap; gap: 12px; }
.title-art { position: relative; height: 690px; }
.photo-card {
  position: absolute; overflow: hidden; border-radius: 18px; border: 1px solid rgba(242,235,222,.18);
  background: var(--panel); box-shadow: 0 34px 80px rgba(0,0,0,.55);
}
.photo-card img { width: 100%; height: 100%; object-fit: cover; display: block; }
.photo-card .label {
  position: absolute; top: 14px; left: 14px; padding: 6px 10px; border-radius: 7px;
  background: rgba(7,12,10,.80); border: 1px solid rgba(242,235,222,.16);
  font-family: var(--mono); font-size: 13px; color: var(--paper);
}
.photo-card .score {
  position: absolute; top: 14px; right: 14px; padding: 6px 9px; border-radius: 7px;
  background: rgba(7,12,10,.80); border: 1px solid rgba(242,181,107,.38);
  font-family: var(--mono); font-size: 13px; color: var(--amber-bright);
}
.photo-card .bbox {
  position: absolute; border: 2px solid var(--amber); border-radius: 3px;
  box-shadow: 0 0 0 1px rgba(7,12,10,.35), inset 0 0 0 1px rgba(7,12,10,.25);
}
.photo-card .time {
  position: absolute; left: 14px; bottom: 14px; padding: 6px 10px; border-radius: 7px;
  background: rgba(7,12,10,.82); border: 1px solid rgba(242,235,222,.16);
  font-family: var(--mono); font-size: 13px; color: var(--paper);
}
.photo-card.main { width: 520px; height: 350px; top: 22px; right: 0; transform: rotate(1.4deg); }
.photo-card.main .time { left: auto; right: 14px; }
.photo-card.cat { width: 360px; height: 480px; left: 0; bottom: 34px; transform: rotate(-2.2deg); }
.photo-card.market { width: 300px; height: 218px; right: 22px; bottom: 96px; transform: rotate(2.5deg); }
.photo-card .cap-wave { position: absolute; inset: 0; background: linear-gradient(180deg, transparent 55%, rgba(7,12,10,.55)); pointer-events: none; }
.query-float {
  position: absolute; left: 214px; top: 70px; z-index: 5; width: 390px; padding: 18px 20px;
  border-radius: 14px; border: 1px solid rgba(242,181,107,.42); background: rgba(11,17,15,.93);
  box-shadow: 0 22px 60px rgba(0,0,0,.55);
}
.query-float .q-k { font-family: var(--mono); font-size: 12px; letter-spacing: .16em; color: var(--mint); margin-bottom: 8px; }
.query-float .q-t { font-family: var(--display); font-size: 24px; font-weight: 600; line-height: 1.08; letter-spacing: -0.02em; }
.query-float .q-f { margin-top: 12px; font-family: var(--mono); font-size: 13px; color: var(--amber-bright); }

/* --- 02 mission ------------------------------------------------------------ */
.mission-grid {
  position: absolute; inset: 96px 100px 86px 104px; display: grid;
  grid-template-columns: 0.95fr 1.05fr; gap: 70px; align-items: center;
}
.mission-copy h2 { font-size: 92px; line-height: .94; margin: 30px 0 30px; }
.mission-copy h2 em { font-style: normal; color: var(--amber); }
.mission-copy p { font-size: 25px; line-height: 1.5; color: var(--paper-dim); max-width: 650px; margin: 0 0 32px; }
.mission-facts { display: flex; gap: 12px; flex-wrap: wrap; }
.brief-card {
  position: relative; border-radius: 22px; border: 1px solid var(--line-strong);
  background: linear-gradient(160deg, #14211c 0%, #0d1613 100%);
  padding: 34px 38px 34px; box-shadow: 0 40px 90px rgba(0,0,0,.5); overflow: hidden;
}
.brief-card::before, .brief-card::after {
  content: ''; position: absolute; left: 0; right: 0; height: 11px;
  background-image: repeating-linear-gradient(90deg, rgba(242,235,222,.20) 0 18px, transparent 18px 40px);
}
.brief-card::before { top: 20px; }
.brief-card::after { bottom: 20px; }
.brief-head { display: flex; justify-content: space-between; align-items: center; margin: 12px 0 34px; }
.brief-head .id { font-family: var(--mono); font-size: 14px; letter-spacing: .15em; color: var(--mint); }
.brief-head .tag { font-family: var(--mono); font-size: 13px; color: var(--faint); border: 1px solid var(--line); border-radius: 999px; padding: 6px 12px; }
.brief-label { font-family: var(--mono); font-size: 14px; letter-spacing: .16em; color: var(--faint); text-transform: uppercase; margin-bottom: 14px; }
.brief-query {
  font-family: var(--display); font-size: 56px; font-weight: 600; line-height: 1.04;
  letter-spacing: -0.03em; color: var(--paper); margin: 0 0 14px;
}
.brief-query span { color: var(--amber); }
.brief-sub { font-size: 20px; color: var(--muted); margin: 0 0 32px; }
.brief-strip { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; margin-top: 4px; }
.brief-thumb {
  position: relative; height: 196px; border-radius: 12px; overflow: hidden;
  border: 1px solid rgba(242,235,222,.16); background: #0a120f;
}
.brief-thumb img { width: 100%; height: 100%; object-fit: cover; display: block; }
.brief-thumb span {
  position: absolute; left: 9px; bottom: 9px; padding: 5px 8px; border-radius: 6px;
  background: rgba(7,12,10,.82); font-family: var(--mono); font-size: 12px; color: var(--paper);
}
.brief-foot { display: flex; justify-content: space-between; margin-top: 30px; padding-top: 22px; border-top: 1px dashed var(--line-strong); font-family: var(--mono); font-size: 14px; color: var(--muted); }
.brief-foot b { color: var(--amber-bright); font-weight: 500; }

/* --- 08 chiffres ----------------------------------------------------------- */
.stats-grid {
  position: absolute; inset: 92px 100px 82px 104px; display: grid;
  grid-template-columns: 0.82fr 1.18fr; gap: 72px; align-items: center;
}
.stats-copy h2 { font-size: 88px; line-height: .95; margin: 30px 0 28px; }
.stats-copy h2 em { font-style: normal; color: var(--amber); }
.stats-copy p { font-size: 23px; line-height: 1.5; color: var(--paper-dim); margin: 0 0 28px; max-width: 560px; }
.stats-note {
  border-left: 2px solid rgba(143,211,191,.45); padding: 4px 0 4px 20px;
  font-size: 17px; line-height: 1.55; color: var(--muted);
}
.stats-cards { display: grid; grid-template-columns: 1fr 1fr; gap: 22px; }
.stat-card {
  position: relative; min-height: 236px; padding: 30px 34px;
  border-radius: 20px; border: 1px solid var(--line);
  background: linear-gradient(155deg, rgba(23,37,31,.86), rgba(13,22,19,.84));
  display: flex; flex-direction: column; justify-content: space-between; overflow: hidden;
}
.stat-card::after {
  content: ''; position: absolute; right: -50px; top: -50px; width: 160px; height: 160px;
  border-radius: 50%; background: radial-gradient(circle, rgba(242,181,107,.14), transparent 68%);
}
.stat-card .v { font-family: var(--display); font-size: 82px; font-weight: 700; line-height: .9; letter-spacing: -0.04em; color: var(--amber-bright); }
.stat-card .v small { font-family: var(--mono); font-size: 25px; font-weight: 400; letter-spacing: 0; color: var(--amber); margin-left: 5px; }
.stat-card .l { font-family: var(--mono); font-size: 15px; letter-spacing: .13em; text-transform: uppercase; color: var(--paper); margin-bottom: 8px; }
.stat-card .s { font-size: 18px; line-height: 1.4; color: var(--muted); }
.stat-ribbon {
  grid-column: 1 / -1; display: flex; align-items: center; justify-content: space-between; gap: 24px;
  padding: 22px 30px; border-radius: 16px; border: 1px solid rgba(143,211,191,.28);
  background: rgba(143,211,191,.06); font-size: 18px; color: var(--paper-dim);
}
.stat-ribbon .mono { color: var(--mint); font-size: 17px; white-space: nowrap; }
.stat-ribbon b { color: var(--paper); font-weight: 600; }

/* --- 09 fermeture ---------------------------------------------------------- */
.close-grid {
  position: absolute; inset: 96px 100px 90px 104px; display: grid;
  grid-template-columns: 1.08fr 0.92fr; gap: 80px; align-items: center;
}
.close-copy h1 { font-size: 122px; line-height: .9; margin: 34px 0 32px; }
.close-copy h1 em { font-style: normal; color: var(--amber); }
.close-copy p { font-size: 26px; line-height: 1.46; color: var(--paper-dim); max-width: 680px; margin: 0 0 38px; }
.command {
  display: flex; align-items: center; gap: 16px; max-width: 660px; padding: 22px 26px;
  border-radius: 14px; border: 1px solid rgba(242,181,107,.42);
  background: rgba(7,12,10,.78); font-family: var(--mono); font-size: 27px; color: var(--paper);
  box-shadow: 0 20px 50px rgba(0,0,0,.4);
}
.command .prompt { color: var(--amber); }
.command .cursor { width: 12px; height: 28px; background: var(--amber); opacity: .85; margin-left: 4px; }
.close-badges { display: flex; gap: 12px; margin-top: 28px; flex-wrap: wrap; }
.close-art { position: relative; height: 660px; }
.close-shot {
  position: absolute; right: 0; top: 86px; width: 610px; height: 380px; overflow: hidden;
  border-radius: 20px; border: 1px solid var(--line-strong); transform: rotate(1.3deg);
  box-shadow: 0 36px 90px rgba(0,0,0,.55); background: var(--room-deep);
}
.close-shot img { width: 100%; height: 100%; object-fit: cover; }
.close-shot::after { content: ''; position: absolute; inset: 0; background: linear-gradient(180deg, transparent 60%, rgba(7,12,10,.6)); }
.close-card {
  position: absolute; left: 0; bottom: 34px; width: 470px; padding: 26px 28px;
  border-radius: 18px; border: 1px solid rgba(242,181,107,.35);
  background: linear-gradient(160deg, rgba(23,37,31,.97), rgba(10,17,14,.97));
  box-shadow: 0 30px 70px rgba(0,0,0,.55); transform: rotate(-1.5deg);
}
.close-card .k { font-family: var(--mono); font-size: 13px; letter-spacing: .16em; color: var(--mint); margin-bottom: 12px; }
.close-card .t { font-family: var(--display); font-size: 30px; font-weight: 600; line-height: 1.12; letter-spacing: -0.02em; margin-bottom: 14px; }
.close-card .m { font-family: var(--mono); font-size: 14px; line-height: 1.7; color: var(--muted); }
.close-card .m b { color: var(--amber-bright); font-weight: 500; }
.close-foot { position: absolute; left: 104px; right: 100px; bottom: 54px; display: flex; justify-content: space-between; align-items: center; font-family: var(--mono); font-size: 14px; letter-spacing: .08em; color: var(--faint); }
"""

BRAND_SVG = """<svg viewBox="0 0 28 28" width="32" height="32" fill="none" aria-hidden="true">
<rect x="1.5" y="4" width="25" height="20" rx="4" stroke="currentColor" stroke-width="1.8"/>
<circle cx="13" cy="14" r="4.5" stroke="currentColor" stroke-width="1.8"/>
<path d="M16.3 17.3L20 21" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>
<circle cx="22" cy="8" r="1.3" fill="currentColor"/></svg>"""


def page_html(body: str, extra_css: str = "") -> str:
    return (
        "<!doctype html><html lang='fr'><head><meta charset='utf-8'><style>"
        + font_faces() + BASE_CSS + extra_css
        + "</style></head><body>" + body + "</body></html>"
    )


def interface_frame(shot: str, num: str, kicker: str, title: str, sub: str,
                    meta: list[str], tag: str, hint: str) -> str:
    meta_html = f"<span>{hint}</span>" + "<br>".join(meta)
    return page_html(f"""
<div class="frame">
  <div class="screen"><img src="{shot}" alt=""></div>
  <div class="frame-tag"><i></i>FIND-ME · INTERFACE RÉELLE</div>
  <div class="caption">
    <div class="num">{num}<small>{kicker}</small></div>
    <div class="copy"><h2>{title}</h2><p>{sub}</p></div>
    <div class="meta">{meta_html}</div>
  </div>
</div>""", ".screen img { object-position: top center; }")


def build_title(shoot) -> str:
    body = f"""
<div class="frame">
  <div class="perf top"></div><div class="perf bottom"></div>
  <div class="title-top">
    <div class="brand"><span class="brand-mark">{BRAND_SVG}</span><span class="brand-word">find<span class="brand-dot">·</span>me</span></div>
    <div class="stamp">Scénario vidéo · 90 secondes · 16:9</div>
  </div>
  <div class="title-grid">
    <div class="title-copy">
      <p class="kicker">Recherche visuelle locale — images &amp; vidéos</p>
      <h1><span class="light">Retrouvez</span><span class="amber">le plan.</span></h1>
      <p class="title-lede">503 photos, 2 h 05 de vidéo, une phrase en français.
        Le bon extrait s’ouvre au bon instant, sans qu’une seule requête quitte la machine.</p>
      <div class="title-chips">
        <span class="chip"><b>87 ms</b> médian</span>
        <span class="chip mint"><b>100 %</b> local</span>
        <span class="chip"><b>14 716</b> segments</span>
        <span class="chip">4 Go de VRAM</span>
      </div>
    </div>
    <div class="title-art">
      <div class="photo-card main">
        <img src="{shoot['tram']}" alt="">
        <div class="bbox" style="left:22%; top:27%; width:66%; height:55%;"></div>
        <div class="label">objet · train</div><div class="score">0.159</div>
        <div class="time">▣ 482_tram… · image</div>
      </div>
      <div class="photo-card cat">
        <img src="{shoot['umbrella']}" alt="">
        <div class="bbox" style="left:8%; top:5%; width:66%; height:46%;"></div>
        <div class="label">objet · umbrella</div><div class="score">0.998</div>
      </div>
      <div class="photo-card market">
        <img src="{shoot['flowers']}" alt="">
        <div class="label">scène · marché</div><div class="score">0.145</div>
      </div>
      <div class="query-float">
        <div class="q-k">REQUÊTE · FRANÇAIS</div>
        <div class="q-t">« un parapluie rouge avec un chat tigré dessous »</div>
        <div class="q-f">→ parapluie 0.998 · deux chats</div>
      </div>
    </div>
  </div>
</div>"""
    return page_html(body)


def build_mission(shoot) -> str:
    body = f"""
<div class="frame">
  <div class="perf top"></div><div class="perf bottom"></div>
  <div class="mission-grid">
    <div class="mission-copy">
      <p class="kicker amber">Le cas · 0:08</p>
      <h2 class="display">2 h 05 de vidéo.<br>503 photos.<br><em>Une question.</em></h2>
      <p>Un archiviste doit retrouver le plan où un train traverse un passage à niveau.
        Pas de nuage, pas de clé API, pas de mot-clé à deviner : une phrase, et le moteur
        parcourt tout le dossier local.</p>
      <div class="mission-facts">
        <span class="chip"><b>581</b> médias</span>
        <span class="chip"><b>78</b> vidéos</span>
        <span class="chip mint"><b>0</b> requête réseau</span>
      </div>
    </div>
    <div class="brief-card">
      <div class="brief-head"><span class="id">FICHE DE MISSION · ARCHIVE 07</span><span class="tag">AVANT LE MONTAGE</span></div>
      <div class="brief-label">Ce que l’on cherche</div>
      <p class="brief-query">« <span>un train</span> qui traverse un passage à niveau »</p>
      <p class="brief-sub">Décrit en français, sans filtre ni identifiant de fichier.</p>
      <div class="brief-strip">
        <div class="brief-thumb"><img src="{shoot['tram']}" alt=""><span>image · 482_tram</span></div>
        <div class="brief-thumb"><img src="{shoot['umbrella']}" alt=""><span>image · 495_umbrella</span></div>
        <div class="brief-thumb"><img src="{shoot['flowers']}" alt=""><span>image · 210_flowers</span></div>
      </div>
      <div class="brief-foot"><span>Index local <b>71 Mo</b> · 14 716 segments</span><span>2 h 05 de vidéo · <b>27 Mo/h</b></span></div>
    </div>
  </div>
</div>"""
    return page_html(body)


def build_stats() -> str:
    body = f"""
<div class="frame">
  <div class="perf top"></div><div class="perf bottom"></div>
  <div class="stats-grid">
    <div class="stats-copy">
      <p class="kicker amber">Mesuré · dev</p>
      <h2 class="display">Des chiffres<br><em>vérifiables.</em></h2>
      <p>Benchmark v2 scellé : 100 requêtes positives (<b>50 dev</b> / 50 test) et
        8 négatives, corpus Wikimedia crédité. Le gain temporel est mesuré sur <b>dev</b>
        avant tout gel.</p>
      <div class="stats-note">
        Split test évalué une seule fois, avant l’agrégation temporelle :
        R@1 64 %, R@5 92 %, R@10 96 %, mAP 0,691. Aucun réglage n’a été fait dessus.
      </div>
    </div>
    <div class="stats-cards">
      <div class="stat-card">
        <div class="v">88<small>%</small></div>
        <div><div class="l">R@1 — dev</div><div class="s">84 % avant agrégation temporelle (±2 s, σ = 1 s).</div></div>
      </div>
      <div class="stat-card">
        <div class="v">87<small>ms</small></div>
        <div><div class="l">Latence médiane</div><div class="s">Embedding + recherche à chaud ; p95 92 ms.</div></div>
      </div>
      <div class="stat-card">
        <div class="v">71<small>Mo</small></div>
        <div><div class="l">Index complet</div><div class="s">14 716 segments int8 + vignettes ; ≈ 27 Mo/h de vidéo.</div></div>
      </div>
      <div class="stat-card">
        <div class="v">100<small>%</small></div>
        <div><div class="l">Local</div><div class="s">0 requête externe, 0 clé API, CSP stricte.</div></div>
      </div>
      <div class="stat-ribbon">
        <span><b>Agrégation temporelle</b> — lissage gaussien des frames vidéo avant fusion</span>
        <span class="mono">R@1 84 → 88 · R@5 98 → 100 · mAP 0,871 → 0,899</span>
      </div>
    </div>
  </div>
</div>"""
    return page_html(body)


def build_close(shoot) -> str:
    body = f"""
<div class="frame">
  <div class="perf top"></div><div class="perf bottom"></div>
  <div class="close-grid">
    <div class="close-copy">
      <p class="kicker amber">À vous · 1:24</p>
      <h1 class="display">Essayez-le <em>en local.</em></h1>
      <p>Un dossier, une commande, une phrase.
        Le corpus de démonstration est téléchargé et vérifié par SHA-256, l’index se
        construit sur votre machine, puis l’interface s’ouvre sur
        <span class="mono" style="color:var(--mint)">127.0.0.1:8765</span>.</p>
      <div class="command"><span class="prompt">$</span><span>./scripts/demo.sh</span><span class="cursor"></span></div>
      <div class="close-badges">
        <span class="chip">Code MIT</span>
        <span class="chip">Polices OFL</span>
        <span class="chip mint">Sans clé ni compte</span>
        <span class="chip">Français ou anglais</span>
      </div>
    </div>
    <div class="close-art">
      <div class="close-shot"><img src="{shoot['results']}" alt=""></div>
      <div class="close-card">
        <div class="k">LE BON PLAN, AU BON INSTANT</div>
        <div class="t">« un train qui traverse un passage à niveau »</div>
        <div class="m">→ <b>train · 0.860</b> · 0:20 – 0:21<br>→ boîte SVG, lecteur borné, lien partageable<br>→ <b>87 ms</b> en médiane, localement</div>
      </div>
    </div>
  </div>
  <div class="close-foot">
    <span>FIND-ME · RECHERCHE VISUELLE LOCALE · CODE MIT</span>
    <span>GITHUB.COM/THEGENTLEMAN31/FIND-ME · CORPUS WIKIMEDIA CRÉDITÉ</span>
  </div>
</div>"""
    return page_html(body)


def render(playwright_page, html: str, out: Path) -> None:
    playwright_page.set_content(html, wait_until="load")
    playwright_page.evaluate("document.fonts.ready")
    playwright_page.wait_for_timeout(180)
    playwright_page.screenshot(path=str(out), clip={"x": 0, "y": 0, "width": 1920, "height": 1080})


def main() -> int:
    parser = argparse.ArgumentParser(description="Génère le storyboard 16:9 du scénario vidéo Find-me.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8765", help="Serveur Find-me en cours d'exécution.")
    parser.add_argument("--out-dir", default="docs/storyboard", help="Dossier de sortie des planches.")
    args = parser.parse_args()

    missing = [str(p) for p in PHOTOS.values() if not p.is_file()]
    if missing:
        print("Photos manquantes (corpus) :", ", ".join(missing))
        return 2

    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", detect_browsers_path() or "")
    if not os.environ.get("PLAYWRIGHT_BROWSERS_PATH"):
        os.environ.pop("PLAYWRIGHT_BROWSERS_PATH", None)
    from playwright.sync_api import sync_playwright

    base = args.base_url.rstrip("/")
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    shoot = {
        key: data_uri(path, "image/jpeg") for key, path in PHOTOS.items()
    }

    with tempfile.TemporaryDirectory(prefix="findme-storyboard-") as tmp:
        tmp_path = Path(tmp)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            ctx = browser.new_context(viewport={"width": 1920, "height": 900}, locale="fr-FR")
            page = ctx.new_page()

            def live(name: str, url: str, wait: str) -> str:
                page.goto(base + url, wait_until="networkidle")
                page.evaluate("document.fonts.ready")
                page.wait_for_selector(wait, timeout=30000)
                page.wait_for_timeout(450)
                path = tmp_path / f"{name}.png"
                page.screenshot(path=str(path), clip={"x": 0, "y": 0, "width": 1920, "height": 900})
                return data_uri(path, "image/png")

            shoot["home"] = live("home", "/", "h1")
            shoot["results"] = live(
                "results",
                "/?q=un+train+qui+traverse+un+passage+%C3%A0+niveau&top=24",
                ".result-card",
            )

            # Modale vidéo : attendre les métadonnées puis le seek sur t_best.
            page.goto(
                base + "/?q=un+train+qui+traverse+un+passage+%C3%A0+niveau&top=24&seg=3589",
                wait_until="networkidle",
            )
            page.wait_for_selector("[role=dialog] video", timeout=30000)
            page.wait_for_function(
                "document.querySelector('[role=dialog] video').readyState >= 1", timeout=15000
            )
            page.wait_for_timeout(1600)
            video_path = tmp_path / "video.png"
            page.screenshot(path=str(video_path), clip={"x": 0, "y": 0, "width": 1920, "height": 900})
            shoot["video"] = data_uri(video_path, "image/png")

            # Modale image avec boîtes.
            page.goto(
                base + "/?q=un+parapluie+rouge+avec+un+chat+tigr%C3%A9+dessous&top=24&seg=1933",
                wait_until="networkidle",
            )
            page.wait_for_selector("[role=dialog] svg.box-overlay", timeout=30000)
            page.wait_for_timeout(900)
            image_path = tmp_path / "image.png"
            page.screenshot(path=str(image_path), clip={"x": 0, "y": 0, "width": 1920, "height": 900})
            shoot["image"] = data_uri(image_path, "image/png")

            shoot["confidence"] = live(
                "confidence",
                "/?q=une+girafe+sur+un+toit+enneig%C3%A9",
                ".confidence-banner",
            )
            ctx.close()

            # Planches composées (polices et images embarquées en data URI).
            composer = browser.new_page(viewport={"width": 1920, "height": 1080})
            plans = [
                ("01-titre.png", build_title(shoot)),
                ("02-mission.png", build_mission(shoot)),
                (
                    "03-accueil.png",
                    interface_frame(
                        shoot["home"], "03 / 09", "DÉCRIRE",
                        "On décrit la scène comme on la raconterait.",
                        "« un tramway rouge », « un parapluie rouge avec un chat tigré dessous » : "
                        "le champ accepte le français ou l’anglais, sans clé ni compte.",
                        ["FR → EN local", "0 requête réseau"],
                        "FIND-ME · ACCUEIL",
                        "REPÈRE",
                    ),
                ),
                (
                    "04-resultats.png",
                    interface_frame(
                        shoot["results"], "04 / 09", "REPÉRER",
                        "Une phrase suffit pour trouver le plan.",
                        "Parmi 14 716 segments, les résultats montrent score, type de média, "
                        "objet détecté et timestamp ; un seul extrait par média.",
                        ["2 h 05 indexées", "24 résultats"],
                        "FIND-ME · RÉSULTATS",
                        "REPÈRE",
                    ),
                ),
                (
                    "05-modale-video.png",
                    interface_frame(
                        shoot["video"], "05 / 09", "VISIONNER",
                        "Le lecteur s’ouvre au bon instant : 0:20.",
                        "Boîte d’objet superposée, lecture bornée au segment, boucle et "
                        "lien profond partageable — sans quitter le navigateur local.",
                        ["segment 0:20 – 0:21", "train · 0.860"],
                        "FIND-ME · MODALE VIDÉO",
                        "REPÈRE",
                    ),
                ),
                (
                    "06-modale-image.png",
                    interface_frame(
                        shoot["image"], "06 / 09", "VÉRIFIER",
                        "Deux objets, deux boîtes : parapluie et chat.",
                        "Une requête relationnelle (« avec un chat tigré dessous ») retrouve "
                        "l’image, puis l’overlay SVG et la liste des boîtes permettent de vérifier.",
                        ["score 0.179", "umbrella + cat"],
                        "FIND-ME · MODALE IMAGE",
                        "REPÈRE",
                    ),
                ),
                (
                    "07-confiance.png",
                    interface_frame(
                        shoot["confidence"], "07 / 09", "DOUTER",
                        "Quand la scène n’existe pas, le moteur le dit.",
                        "Pas de rejet binaire : sous le repère de 0,125, une bannière "
                        "« correspondance ténue » prévient sans masquer les résultats.",
                        ["négative · 0.119", "3/4 signalées sur dev"],
                        "FIND-ME · CONFIANCE",
                        "REPÈRE",
                    ),
                ),
                ("08-chiffres.png", build_stats()),
                ("09-fermeture.png", build_close(shoot)),
            ]
            for name, html in plans:
                render(composer, html, out_dir / name)
                print("→", out_dir / name)
            browser.close()

    print(f"OK storyboard : {len(list(out_dir.glob('*.png')))} planches 1920×1080 dans {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
