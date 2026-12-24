/* Find-me — interface locale */
const $ = (s) => document.querySelector(s);

const EXAMPLES = [
  "une femme en robe rouge",
  "une voiture rouge",
  "une foule de personnes",
  "un chien",
  "des personnes qui marchent",
  "une rue",
];

const state = { lastResults: [] };

function fmtTime(t) {
  if (t === null || t === undefined || t < 0) return "";
  const m = Math.floor(t / 60);
  const s = Math.floor(t % 60);
  return `${m}:${String(s).padStart(2, "0")}`;
}

async function loadStats() {
  try {
    const r = await fetch("/api/stats");
    const st = await r.json();
    $("#stats").innerHTML =
      `<span class="pulse"></span> ${st.media} médias · ${st.segments} extraits · 100 % local`;
  } catch (e) {
    $("#stats").textContent = "index indisponible";
  }
}

function renderChips() {
  const box = $("#chips");
  EXAMPLES.forEach((text) => {
    const b = document.createElement("button");
    b.className = "chip";
    b.type = "button";
    b.textContent = text;
    b.onclick = () => { $("#q").value = text; doSearch(text); };
    box.appendChild(b);
  });
}

function makeCard(r, i) {
  const card = document.createElement("button");
  card.className = "card";
  card.type = "button";
  card.style.animationDelay = `${Math.min(i * 25, 400)}ms`;

  const t0 = r.t_start, t1 = r.t_end;
  const hasTime = t0 !== null && t0 !== undefined && t0 >= 0;
  const timeLabel = hasTime
    ? (t1 !== null && t1 !== undefined && Math.abs(t1 - t0) > 0.05
        ? `${fmtTime(t0)} – ${fmtTime(t1)}` : fmtTime(t0))
    : "";

  const thumb = document.createElement("div");
  thumb.className = "thumb";
  const img = document.createElement("img");
  img.loading = "lazy";
  img.alt = r.label || "extrait";
  img.src = `/crop/${r.seg_id}`;
  thumb.appendChild(img);

  const pill = document.createElement("span");
  pill.className = "pill";
  pill.textContent = r.label || r.kind;
  thumb.appendChild(pill);

  const score = document.createElement("span");
  score.className = "pill score dur";
  score.textContent = Number(r.score).toFixed(2);
  thumb.appendChild(score);

  if (hasTime) {
    const when = document.createElement("span");
    when.className = "when times";
    when.textContent = timeLabel;
    thumb.appendChild(when);
  }

  const meta = document.createElement("div");
  meta.className = "meta";
  const name = document.createElement("div");
  name.className = "name";
  name.textContent = r.media_path.split("/").pop();
  const sub = document.createElement("div");
  sub.className = "sub";
  const kind = document.createElement("span");
  kind.textContent = r.media_kind === "video" ? "vidéo" : "image";
  const extra = document.createElement("span");
  extra.textContent = hasTime ? timeLabel : (r.kind === "object" ? "objet" : "scène");
  sub.appendChild(kind); sub.appendChild(extra);
  meta.appendChild(name); meta.appendChild(sub);

  card.appendChild(thumb);
  card.appendChild(meta);
  card.onclick = () => openModal(r);
  return card;
}

async function doSearch(q) {
  q = (q || "").trim();
  if (!q) return;
  history.replaceState(null, "", `?q=${encodeURIComponent(q)}`);
  $("#hero").classList.add("compact");
  $("#results-section").hidden = false;
  $("#empty").hidden = true;
  $("#results").innerHTML = "";
  $("#result-count").textContent = "Recherche…";
  $("#result-time").textContent = "";

  let data;
  try {
    const r = await fetch(`/api/search?q=${encodeURIComponent(q)}&top=24`);
    data = await r.json();
  } catch (e) {
    $("#result-count").textContent = "Erreur de recherche";
    return;
  }
  if (data.error) {
    $("#result-count").textContent = data.error;
    return;
  }
  const results = data.results || [];
  state.lastResults = results;
  $("#result-count").textContent =
    `${results.length} résultat${results.length > 1 ? "s" : ""} pour « ${data.query} »`;
  $("#result-time").textContent = `${data.ms.toFixed(0)} ms`;
  if (!results.length) {
    $("#empty").hidden = false;
    return;
  }
  const frag = document.createDocumentFragment();
  results.forEach((r, i) => frag.appendChild(makeCard(r, i)));
  $("#results").appendChild(frag);
}

function openModal(r) {
  const modal = $("#modal");
  const media = $("#modal-media");
  media.innerHTML = "";
  const hasTime = r.t_start !== null && r.t_start !== undefined && r.t_start >= 0;

  if (r.media_kind === "video") {
    const v = document.createElement("video");
    v.controls = true;
    v.playsInline = true;
    v.preload = "metadata";
    v.src = `/media/${r.media_id}`;
    v.addEventListener("loadedmetadata", () => {
      const start = hasTime ? Math.max(0, r.t_start) : 0;
      try { v.currentTime = start + 0.02; } catch (e) {}
    });
    v.addEventListener("seeked", () => { v.play().catch(() => {}); }, { once: true });
    media.appendChild(v);
  } else {
    const img = document.createElement("img");
    img.src = `/media/${r.media_id}`;
    img.alt = r.label || "";
    media.appendChild(img);
  }

  const label = $("#modal-label");
  label.textContent = r.label || r.kind;
  $("#modal-score").textContent = `similarité ${Number(r.score).toFixed(3)}`;
  $("#modal-meta").textContent =
    `${r.media_path}${hasTime ? ` · ${r.t_start.toFixed(1)} s → ${(r.t_end ?? r.t_start).toFixed(1)} s` : ""}` +
    (r.duration ? ` · durée ${fmtTime(r.duration)}` : "");

  const actions = $("#modal-actions");
  actions.innerHTML = "";
  const open = document.createElement("a");
  open.className = "btn";
  open.href = `/media/${r.media_id}${hasTime ? `#t=${Math.max(0, r.t_start)}` : ""}`;
  open.target = "_blank";
  open.rel = "noopener";
  open.textContent = "Ouvrir le média";
  actions.appendChild(open);

  modal.hidden = false;
  document.body.style.overflow = "hidden";
}

function closeModal() {
  const modal = $("#modal");
  modal.hidden = true;
  document.body.style.overflow = "";
  const media = $("#modal-media");
  const v = media.querySelector("video");
  if (v) { v.pause(); v.removeAttribute("src"); v.load(); }
  media.innerHTML = "";
}

function init() {
  loadStats();
  renderChips();
  $("#search-form").addEventListener("submit", (e) => {
    e.preventDefault();
    doSearch($("#q").value);
  });
  $("#modal-close").addEventListener("click", closeModal);
  document.querySelector("[data-close]").addEventListener("click", closeModal);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !$("#modal").hidden) closeModal();
    if (e.key === "/" && document.activeElement !== $("#q")) {
      e.preventDefault(); $("#q").focus();
    }
  });
  const params = new URLSearchParams(location.search);
  const q = params.get("q");
  if (q) { $("#q").value = q; doSearch(q); }
}

init();
