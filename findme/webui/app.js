/* Find-me — interface locale (sans dépendance ni requête externe) */
"use strict";

const $ = (selector) => document.querySelector(selector);
const EXAMPLES = [
  "une femme en robe rouge",
  "une voiture rouge",
  "une foule de personnes",
  "un chien",
  "des personnes qui marchent",
  "une rue",
];
const LABEL_FR = {
  person: "personne", car: "voiture", dog: "chien", "teddy bear": "peluche",
  motorcycle: "moto", chair: "chaise", umbrella: "parapluie", horse: "cheval",
  bus: "bus", train: "train", "dining table": "table", "potted plant": "plante",
  kite: "cerf-volant", bench: "banc", truck: "camion", "traffic light": "feu",
  tie: "cravate", suitcase: "valise", "sports ball": "ballon", handbag: "sac",
  bicycle: "vélo", bottle: "bouteille", cup: "tasse", book: "livre", cat: "chat",
  bird: "oiseau", boat: "bateau", airplane: "avion", skateboard: "skateboard",
  scene: "scène",
};
const NF = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 2, minimumFractionDigits: 2 });
const NF3 = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 3, minimumFractionDigits: 3 });
const state = {
  results: [],
  query: "",
  activeIndex: -1,
  controller: null,
  seq: 0,
  lastFocus: null,
  labels: [],
  filters: { media: "all", space: "all", label: "", sort: "relevance", top: "24" },
  modalVideo: null,
};

function labelFr(raw) {
  if (!raw) return "";
  return LABEL_FR[raw] || raw;
}

function fmtTime(t, withDecimals = false) {
  if (t === null || t === undefined || Number.isNaN(Number(t)) || t < 0) return "0:00";
  const total = Math.max(0, Number(t));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = Math.floor(total % 60);
  const base = h > 0
    ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`
    : `${m}:${String(s).padStart(2, "0")}`;
  return withDecimals ? `${base}.${Math.floor((total % 1) * 10)}` : base;
}

function fmtRange(r) {
  const t0 = r.t_start;
  if (t0 === null || t0 === undefined || t0 < 0) return "";
  const t1 = r.t_end;
  const hasSpan = t1 !== null && t1 !== undefined && Math.abs(t1 - t0) > 0.05;
  return hasSpan ? `${fmtTime(t0)} – ${fmtTime(t1)}` : fmtTime(t0);
}

function fmtDuration(sec) {
  if (!sec) return "";
  return fmtTime(sec);
}

function mediaName(path) {
  return String(path || "").split("/").pop();
}

function showToast(message) {
  const toast = $("#toast");
  toast.textContent = message;
  toast.hidden = false;
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => { toast.hidden = true; }, 2200);
}

async function copyText(text, okMessage) {
  try {
    await navigator.clipboard.writeText(text);
    showToast(okMessage);
  } catch (e) {
    showToast("Copie impossible dans ce navigateur");
  }
}

/* --- statistiques + facettes --------------------------------------------- */
async function loadStats() {
  const el = $("#stats");
  try {
    const r = await fetch("/api/stats");
    if (!r.ok) throw new Error("stats");
    const st = await r.json();
    el.replaceChildren();
    const dot = document.createElement("span");
    dot.className = "pulse";
    dot.setAttribute("aria-hidden", "true");
    el.appendChild(dot);
    el.appendChild(document.createTextNode(
      ` ${st.media} médias · ${st.segments} extraits · ${st.videos} vidéos`));
    populateLabels(st.labels || []);
    if (!st.media) {
      $("#result-count").textContent = "Index vide : lancez findme index <dossier>";
    }
  } catch (e) {
    el.textContent = "index indisponible";
  }
}

function populateLabels(labels) {
  state.labels = labels;
  const select = $("#f-label");
  const current = select.value;
  select.replaceChildren();
  const all = document.createElement("option");
  all.value = "";
  all.textContent = "Tous";
  select.appendChild(all);
  labels.forEach(({ id, count }) => {
    const opt = document.createElement("option");
    opt.value = id;
    opt.textContent = `${labelFr(id)} (${count})`;
    select.appendChild(opt);
  });
  if ([...select.options].some((o) => o.value === current)) select.value = current;
}

function renderChips() {
  const box = $("#chips");
  EXAMPLES.forEach((text) => {
    const b = document.createElement("button");
    b.className = "chip";
    b.type = "button";
    b.textContent = text;
    b.addEventListener("click", () => {
      $("#q").value = text;
      doSearch(text, { push: true });
    });
    box.appendChild(b);
  });
}

/* --- URL ----------------------------------------------------------------- */
function readUrlState() {
  const p = new URLSearchParams(location.search);
  const f = state.filters;
  f.media = p.get("media") || "all";
  f.space = p.get("space") || "all";
  f.label = p.get("label") || "";
  f.sort = p.get("sort") || "relevance";
  f.top = p.get("top") || "24";
  if (!["all", "image", "video"].includes(f.media)) f.media = "all";
  if (!["all", "object", "frame"].includes(f.space)) f.space = "all";
  if (!["relevance", "recent", "name"].includes(f.sort)) f.sort = "relevance";
  if (!["12", "24", "48", "100"].includes(f.top)) f.top = "24";
  syncFilterInputs();
  return { q: (p.get("q") || "").trim(), seg: p.get("seg") };
}

function syncFilterInputs() {
  const f = state.filters;
  $("#f-media").value = f.media;
  $("#f-space").value = f.space;
  $("#f-label").value = f.label;
  $("#f-label").value = [...$("#f-label").options].some((o) => o.value === f.label) ? f.label : "";
  if ($("#f-label").value !== f.label) f.label = "";
  $("#f-sort").value = f.sort;
  $("#f-top").value = f.top;
  const dirty = f.media !== "all" || f.space !== "all" || f.label || f.sort !== "relevance" || f.top !== "24";
  $("#reset-filters").hidden = !dirty;
}

function buildUrl(q, extra = {}) {
  const p = new URLSearchParams();
  const f = state.filters;
  if (q) p.set("q", q);
  if (f.media !== "all") p.set("media", f.media);
  if (f.space !== "all") p.set("space", f.space);
  if (f.label) p.set("label", f.label);
  if (f.sort !== "relevance") p.set("sort", f.sort);
  if (f.top !== "24") p.set("top", f.top);
  if (extra.seg !== undefined && extra.seg !== null) p.set("seg", String(extra.seg));
  const s = p.toString();
  return s ? `/?${s}` : "/";
}

/* --- rendu des cartes ---------------------------------------------------- */
function makeCard(r, index) {
  const card = document.createElement("button");
  card.className = "card";
  card.type = "button";
  card.style.animationDelay = `${Math.min(index * 22, 360)}ms`;
  const hasTime = r.t_start !== null && r.t_start !== undefined && r.t_start >= 0;
  const timeLabel = fmtRange(r);
  const labelText = labelFr(r.label || r.kind);

  const thumb = document.createElement("div");
  thumb.className = "thumb";
  const img = document.createElement("img");
  img.loading = "lazy";
  img.decoding = "async";
  img.alt = labelText || "extrait";
  img.src = `/crop/${r.seg_id}`;
  img.addEventListener("error", () => { img.style.visibility = "hidden"; });
  thumb.appendChild(img);

  const labelBadge = document.createElement("span");
  labelBadge.className = "badge label";
  labelBadge.textContent = labelText;
  thumb.appendChild(labelBadge);

  const scoreBadge = document.createElement("span");
  scoreBadge.className = "badge score";
  scoreBadge.textContent = NF.format(Number(r.score));
  scoreBadge.title = `Similarité : ${Number(r.score).toFixed(4)}`;
  scoreBadge.setAttribute("aria-label", `similarité ${NF.format(Number(r.score))}`);
  thumb.appendChild(scoreBadge);

  if (hasTime) {
    const timeBadge = document.createElement("span");
    timeBadge.className = "badge time";
    timeBadge.textContent = timeLabel;
    thumb.appendChild(timeBadge);
  }

  const kindBadge = document.createElement("span");
  kindBadge.className = "badge kind";
  kindBadge.textContent = r.media_kind === "video" ? "vidéo" : "image";
  thumb.appendChild(kindBadge);

  const meta = document.createElement("div");
  meta.className = "meta";
  const name = document.createElement("div");
  name.className = "name";
  name.textContent = mediaName(r.media_path);
  name.title = r.media_path;
  const sub = document.createElement("div");
  sub.className = "sub";
  const left = document.createElement("span");
  left.textContent = r.kind === "object" ? "objet détecté" : "scène entière";
  const right = document.createElement("span");
  right.textContent = hasTime ? timeLabel : "";
  sub.append(left, right);
  meta.append(name, sub);

  card.append(thumb, meta);
  card.setAttribute("aria-label",
    `${labelText}, ${r.media_kind === "video" ? "vidéo" : "image"} ${mediaName(r.media_path)}` +
    `${hasTime ? ", " + timeLabel : ""}, similarité ${NF.format(Number(r.score))}`);
  card.addEventListener("click", () => openModal(index));
  return card;
}

function makeSkeleton(n = 8) {
  const frag = document.createDocumentFragment();
  for (let i = 0; i < n; i++) {
    const card = document.createElement("div");
    card.className = "card";
    const thumb = document.createElement("div");
    thumb.className = "thumb";
    card.appendChild(thumb);
    frag.appendChild(card);
  }
  return frag;
}

function setView(name) {
  const loading = name === "loading";
  $("#progress").hidden = !loading;
  $("#skeleton").hidden = !loading;
  $("#grid").hidden = loading || name === "error";
  $("#grid").setAttribute("aria-busy", loading ? "true" : "false");
  $("#empty").hidden = name !== "empty";
  $("#error").hidden = name !== "error";
  if (loading) {
    const sk = $("#skeleton");
    if (!sk.childElementCount) sk.appendChild(makeSkeleton(8));
  }
  if (name !== "loading") $("#skeleton").replaceChildren();
}

/* --- recherche ----------------------------------------------------------- */
async function doSearch(rawQuery, opts = {}) {
  const q = String(rawQuery || "").trim();
  if (!q) {
    showIdle();
    return;
  }
  if (state.controller) state.controller.abort();
  const controller = new AbortController();
  state.controller = controller;
  const seq = ++state.seq;
  state.query = q;

  $("#hero").classList.add("compact");
  $("#results-section").hidden = false;
  $("#result-count").textContent = "Recherche…";
  $("#result-time").textContent = "";
  $("#submit-btn").disabled = true;
  setView("loading");

  if (opts.push) {
    history.pushState({ q }, "", buildUrl(q));
  } else if (opts.replace) {
    history.replaceState({ q }, "", buildUrl(q));
  } else if (!opts.noHistory) {
    history.replaceState({ q }, "", buildUrl(q));
  }

  const params = new URLSearchParams({ q, top: state.filters.top, media: state.filters.media,
    space: state.filters.space, sort: state.filters.sort });
  if (state.filters.label) params.set("label", state.filters.label);

  let response;
  let data;
  try {
    response = await fetch(`/api/search?${params.toString()}`, { signal: controller.signal });
    data = await response.json().catch(() => ({}));
  } catch (e) {
    if (e.name === "AbortError") return;
    if (seq !== state.seq) return;
    showError("Impossible de joindre le serveur local.");
    return;
  }
  if (seq !== state.seq) return;
  $("#submit-btn").disabled = false;
  if (!response.ok) {
    showError(data.error || `Erreur HTTP ${response.status}.`);
    return;
  }

  const results = data.results || [];
  state.results = results;
  state.query = data.query || q;
  renderCount(data);
  $("#result-time").textContent =
    `${data.ms.toFixed(0)} ms` +
    (data.timings ? ` (texte ${data.timings.embed.toFixed(0)} · recherche ${data.timings.search.toFixed(0)})` : "");

  if (!results.length) {
    state.results = [];
    setView("empty");
    return;
  }
  setView("success");
  const grid = $("#grid");
  grid.replaceChildren();
  const frag = document.createDocumentFragment();
  results.forEach((r, i) => frag.appendChild(makeCard(r, i)));
  grid.appendChild(frag);

  if (opts.openSeg !== undefined && opts.openSeg !== null) {
    const idx = results.findIndex((r) => String(r.seg_id) === String(opts.openSeg));
    if (idx >= 0) openModal(idx, { fromUrl: true });
  }
}

function renderCount(data) {
  const el = $("#result-count");
  el.replaceChildren();
  const total = data.total ?? data.count ?? 0;
  const shown = data.results ? data.results.length : 0;
  const strong = document.createElement("span");
  strong.textContent = shown === total
    ? `${total} résultat${total > 1 ? "s" : ""}`
    : `${shown} résultat${shown > 1 ? "s" : ""} sur ${total}`;
  el.appendChild(strong);
  el.appendChild(document.createTextNode(" pour « "));
  const qSpan = document.createElement("span");
  qSpan.className = "q";
  qSpan.textContent = data.query;
  el.appendChild(qSpan);
  el.appendChild(document.createTextNode(" »"));
}

function showError(message) {
  $("#submit-btn").disabled = false;
  setView("error");
  $("#error-text").textContent = message || "La recherche a échoué.";
  $("#result-count").textContent = "Erreur";
  $("#result-time").textContent = "";
}

function showIdle() {
  if (state.controller) state.controller.abort();
  state.seq++;
  state.results = [];
  state.query = "";
  $("#submit-btn").disabled = false;
  $("#results-section").hidden = true;
  $("#hero").classList.remove("compact");
  if (location.search) history.replaceState(null, "", "/");
}

/* --- filtres ------------------------------------------------------------- */
function applyFiltersFromInputs() {
  state.filters.media = $("#f-media").value;
  state.filters.space = $("#f-space").value;
  state.filters.label = $("#f-label").value;
  state.filters.sort = $("#f-sort").value;
  state.filters.top = $("#f-top").value;
  syncFilterInputs();
}

function onFilterChange() {
  applyFiltersFromInputs();
  if (state.query) doSearch(state.query, { replace: true });
}

function resetFilters() {
  state.filters = { media: "all", space: "all", label: "", sort: "relevance", top: "24" };
  syncFilterInputs();
  if (state.query) doSearch(state.query, { replace: true });
}

/* --- modale -------------------------------------------------------------- */
function focusable(container) {
  return [...container.querySelectorAll(
    'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea, video[controls], [tabindex]:not([tabindex="-1"])'
  )].filter((el) => el.offsetParent !== null || el === document.activeElement);
}

function openModal(index, opts = {}) {
  if (index < 0 || index >= state.results.length) return;
  const r = state.results[index];
  if (!opts.fromUrl) state.lastFocus = document.activeElement;
  state.activeIndex = index;
  const modal = $("#modal");
  const card = modal.querySelector(".modal-card");
  const media = $("#modal-media");
  cleanupVideo();
  media.replaceChildren();

  const hasTime = r.t_start !== null && r.t_start !== undefined && r.t_start >= 0;
  const labelText = labelFr(r.label || r.kind);

  if (r.media_kind === "video") {
    buildVideoPlayer(media, r, hasTime);
  } else {
    const img = document.createElement("img");
    img.alt = labelText || "image";
    img.src = `/media/${r.media_id}`;
    media.appendChild(img);
  }

  $("#modal-title").textContent = labelText;
  $("#modal-score").textContent = `similarité ${NF3.format(Number(r.score))}`;

  const meta = $("#modal-meta");
  meta.replaceChildren();
  const dl = document.createElement("dl");
  const rows = [
    ["Média", r.media_path],
    ["Type", r.media_kind === "video" ? `vidéo${r.duration ? " · " + fmtDuration(r.duration) : ""}` : "image"],
    ["Espace", r.kind === "object" ? "objet détecté" : "scène entière"],
  ];
  if (hasTime) rows.push(["Segment", `${fmtTime(r.t_start)} → ${fmtTime(r.t_end ?? r.t_start)}`]);
  if (r.t_best !== null && r.t_best !== undefined) rows.push(["Meilleur instant", fmtTime(r.t_best, true) + " s"]);
  rows.forEach(([k, v]) => {
    const dt = document.createElement("dt");
    dt.textContent = k;
    const dd = document.createElement("dd");
    dd.textContent = v;
    dl.append(dt, dd);
  });
  meta.appendChild(dl);

  const actions = $("#modal-actions");
  actions.replaceChildren();
  const openLink = document.createElement("a");
  openLink.className = "btn primary";
  openLink.href = `/media/${r.media_id}${hasTime ? `#t=${Math.max(0, r.t_best ?? r.t_start).toFixed(2)}` : ""}`;
  openLink.target = "_blank";
  openLink.rel = "noopener";
  openLink.textContent = "Ouvrir le média";
  actions.appendChild(openLink);

  const copyLink = document.createElement("button");
  copyLink.type = "button";
  copyLink.className = "btn";
  copyLink.textContent = "Copier le lien";
  copyLink.addEventListener("click", () => {
    const url = new URL(buildUrl(state.query, { seg: r.seg_id }), location.origin).href;
    copyText(url, "Lien du résultat copié");
  });
  actions.appendChild(copyLink);

  if (hasTime) {
    const copyTime = document.createElement("button");
    copyTime.type = "button";
    copyTime.className = "btn";
    copyTime.textContent = "Copier le timestamp";
    copyTime.addEventListener("click", () => {
      const t = r.t_best ?? r.t_start;
      copyText(`${fmtTime(t, true)} (${Number(t).toFixed(2)} s)`, "Timestamp copié");
    });
    actions.appendChild(copyTime);
  }

  const copyPath = document.createElement("button");
  copyPath.type = "button";
  copyPath.className = "btn";
  copyPath.textContent = "Copier le chemin";
  copyPath.addEventListener("click", () => copyText(r.media_path, "Chemin copié"));
  actions.appendChild(copyPath);

  $("#modal-prev").disabled = index <= 0;
  $("#modal-next").disabled = index >= state.results.length - 1;

  modal.hidden = false;
  document.body.classList.add("modal-open");
  $("#main").inert = true;
  $("#topbar").inert = true;
  $("#modal-close").focus({ preventScroll: true });
  if (!opts.fromUrl) {
    history.pushState({ q: state.query, seg: r.seg_id }, "", buildUrl(state.query, { seg: r.seg_id }));
  }
  state.modalOpen = true;
}

function cleanupVideo() {
  if (state.modalVideo) {
    const { video, getRaf, onKey } = state.modalVideo;
    const rafId = getRaf ? getRaf() : null;
    if (rafId) cancelAnimationFrame(rafId);
    if (onKey) document.removeEventListener("keydown", onKey);
    try { video.pause(); video.removeAttribute("src"); video.load(); } catch (e) {}
    state.modalVideo = null;
  }
}

function buildVideoPlayer(container, r, hasTime) {
  const video = document.createElement("video");
  video.preload = "metadata";
  video.playsInline = true;
  video.controls = false;
  video.src = `/media/${r.media_id}`;
  container.appendChild(video);

  const loading = document.createElement("div");
  loading.className = "loading-media";
  loading.textContent = "Chargement de la vidéo…";
  container.appendChild(loading);

  const bar = document.createElement("div");
  bar.className = "player-bar";
  const playBtn = document.createElement("button");
  playBtn.type = "button";
  playBtn.className = "btn primary";
  playBtn.textContent = "Lire";
  playBtn.setAttribute("aria-label", "Lire la vidéo");
  const timeEl = document.createElement("span");
  timeEl.className = "player-time";
  const loopLabel = document.createElement("label");
  const loopBox = document.createElement("input");
  loopBox.type = "checkbox";
  const hasSegmentSpan = hasTime && Number(r.t_end) > Number(r.t_start) + 0.1;
  loopBox.checked = hasSegmentSpan;
  loopLabel.append(loopBox, document.createTextNode("Boucler le segment"));
  const statusEl = document.createElement("span");
  statusEl.className = "player-status";
  const fallback = document.createElement("a");
  fallback.className = "btn";
  fallback.href = `/media/${r.media_id}`;
  fallback.target = "_blank";
  fallback.rel = "noopener";
  fallback.textContent = "Ouvrir dans un lecteur externe";
  fallback.hidden = true;
  bar.append(playBtn, timeEl, loopLabel, statusEl, fallback);
  container.appendChild(bar);

  const segStart = hasTime ? Math.max(0, Number(r.t_start)) : 0;
  const rawEnd = hasSegmentSpan ? Number(r.t_end) : Infinity;
  const target = hasTime
    ? Number(r.t_best !== null && r.t_best !== undefined ? r.t_best : segStart)
    : 0;
  let segEnd = rawEnd;
  let ready = false;
  let raf = null;
  if (!hasSegmentSpan) {
    loopBox.disabled = true;
    loopBox.checked = false;
  }

  function updateTime() {
    const cur = video.currentTime || 0;
    timeEl.textContent = `${fmtTime(cur)} / ${fmtTime(video.duration || 0)}`;
  }

  function clampSeek(t) {
    const dur = Number.isFinite(video.duration) && video.duration > 0 ? video.duration : Infinity;
    return Math.min(Math.max(0, t), Math.max(0, dur - 0.05));
  }

  video.addEventListener("loadedmetadata", () => {
    loading.hidden = true;
    ready = true;
    segEnd = Math.min(Number.isFinite(video.duration) ? video.duration : rawEnd,
      Number.isFinite(rawEnd) ? rawEnd : video.duration);
    try { video.currentTime = clampSeek(target); } catch (e) {}
    updateTime();
  });
  video.addEventListener("seeked", updateTime);
  video.addEventListener("timeupdate", updateTime);
  video.addEventListener("waiting", () => { statusEl.textContent = "Mise en mémoire…"; });
  video.addEventListener("playing", () => {
    statusEl.textContent = "";
    playBtn.textContent = "Pause";
    playBtn.setAttribute("aria-label", "Mettre en pause");
    loop();
  });
  video.addEventListener("pause", () => {
    statusEl.textContent = "";
    playBtn.textContent = "Lire";
    playBtn.setAttribute("aria-label", "Lire la vidéo");
    if (raf) { cancelAnimationFrame(raf); raf = null; }
  });
  video.addEventListener("ended", () => {
    if (loopBox.checked && hasSegmentSpan) {
      try { video.currentTime = segStart; } catch (e) {}
      video.play().catch(() => {});
    }
  });
  video.addEventListener("error", () => {
    loading.hidden = true;
    statusEl.textContent = "Format vidéo non lisible par ce navigateur.";
    playBtn.disabled = true;
    fallback.hidden = false;
  });

  function loop() {
    if (video.paused || video.ended || !ready) { raf = null; return; }
    const end = Number.isFinite(segEnd) ? segEnd : Infinity;
    if (loopBox.checked && Number.isFinite(end) && video.currentTime >= end - 0.04) {
      try { video.currentTime = segStart; } catch (e) {}
      video.play().catch(() => {});
    } else if (!loopBox.checked && Number.isFinite(end) && video.currentTime >= end - 0.02) {
      video.pause();
    }
    updateTime();
    raf = requestAnimationFrame(loop);
  }

  playBtn.addEventListener("click", () => {
    if (video.paused) {
      if (Number.isFinite(segEnd) && video.currentTime >= segEnd - 0.05) {
        try { video.currentTime = segStart; } catch (e) {}
      }
      video.play().catch(() => { statusEl.textContent = "Lecture refusée par le navigateur."; });
    } else {
      video.pause();
    }
  });

  function onKey(event) {
    if (event.key === " " && document.activeElement !== playBtn) {
      // espace hors boutons : lecture/pause
      if (event.target.closest && event.target.closest("button, a, input, select, textarea")) return;
      event.preventDefault();
      playBtn.click();
    }
  }
  document.addEventListener("keydown", onKey);
  state.modalVideo = { video, getRaf: () => raf, onKey };
}

function closeModal(opts = {}) {
  const modal = $("#modal");
  if (modal.hidden) return;
  cleanupVideo();
  modal.hidden = true;
  document.body.classList.remove("modal-open");
  $("#main").inert = false;
  $("#topbar").inert = false;
  const prevIndex = state.activeIndex;
  state.activeIndex = -1;
  state.modalOpen = false;
  if (!opts.fromPop) {
    history.replaceState({ q: state.query }, "", buildUrl(state.query));
  }
  if (state.lastFocus && document.contains(state.lastFocus)) {
    state.lastFocus.focus({ preventScroll: true });
  } else if (prevIndex >= 0) {
    const cards = $("#grid").querySelectorAll(".card");
    if (cards[prevIndex]) cards[prevIndex].focus({ preventScroll: true });
  }
}

function stepModal(delta) {
  const next = state.activeIndex + delta;
  if (next < 0 || next >= state.results.length) return;
  openModal(next, { fromUrl: true });
  const seg = state.results[next].seg_id;
  history.replaceState({ q: state.query, seg }, "", buildUrl(state.query, { seg }));
}

/* --- initialisation ------------------------------------------------------ */
async function init() {
  renderChips();
  await loadStats();

  $("#search-form").addEventListener("submit", (event) => {
    event.preventDefault();
    doSearch($("#q").value, { push: true });
  });

  ["#f-media", "#f-space", "#f-label", "#f-sort", "#f-top"].forEach((sel) => {
    $(sel).addEventListener("change", onFilterChange);
  });
  $("#reset-filters").addEventListener("click", resetFilters);
  $("#empty-reset").addEventListener("click", resetFilters);
  $("#retry-btn").addEventListener("click", () => doSearch(state.query, { noHistory: true }));

  $("#modal-close").addEventListener("click", () => closeModal());
  document.querySelector("[data-close]").addEventListener("click", () => closeModal());
  $("#modal-prev").addEventListener("click", () => stepModal(-1));
  $("#modal-next").addEventListener("click", () => stepModal(1));

  document.addEventListener("keydown", (event) => {
    const modal = $("#modal");
    if (!modal.hidden) {
      if (event.key === "Escape") {
        event.preventDefault();
        closeModal();
        return;
      }
      if (event.key === "ArrowLeft" && !event.target.closest("video")) {
        event.preventDefault();
        stepModal(-1);
        return;
      }
      if (event.key === "ArrowRight" && !event.target.closest("video")) {
        event.preventDefault();
        stepModal(1);
        return;
      }
      if (event.key === "Tab") {
        const card = modal.querySelector(".modal-card");
        const items = focusable(card);
        if (!items.length) { event.preventDefault(); card.focus(); return; }
        const first = items[0];
        const last = items[items.length - 1];
        if (event.shiftKey && (document.activeElement === first || document.activeElement === card)) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first.focus();
        }
      }
      return;
    }
    if (event.key === "/" && !event.ctrlKey && !event.metaKey && !event.altKey) {
      const tag = (document.activeElement.tagName || "").toLowerCase();
      if (tag === "input" || tag === "select" || tag === "textarea") return;
      event.preventDefault();
      $("#q").focus();
    }
  });

  window.addEventListener("popstate", () => {
    const { q, seg } = readUrlState();
    if (!q) {
      if (!$("#modal").hidden) closeModal({ fromPop: true });
      showIdle();
      return;
    }
    $("#q").value = q;
    doSearch(q, { noHistory: true, noPush: true, openSeg: seg ?? undefined });
  });

  const { q, seg } = readUrlState();
  if (q) {
    $("#q").value = q;
    doSearch(q, { noHistory: true, openSeg: seg ?? undefined });
  }
}

init();
