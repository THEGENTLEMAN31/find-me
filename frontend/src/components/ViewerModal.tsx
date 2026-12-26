import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { fetchFrame, mediaUrl } from '../api';
import { baseName, formatClock, formatExactTime, scoreLabel } from '../format';
import type { BoxInfo, FrameResponse, Segment } from '../types';

interface Props {
  result: Segment;
  index: number;
  total: number;
  query: string;
  shareUrl: (segId: number) => string;
  onClose: () => void;
  onPrev: () => void;
  onNext: () => void;
  notify: (message: string) => void;
}

async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    /* repli pour les contextes sans Clipboard API */
  }
  const ta = document.createElement('textarea');
  ta.value = text;
  ta.setAttribute('readonly', '');
  ta.className = 'clipboard-proxy';
  document.body.appendChild(ta);
  ta.select();
  let ok = false;
  try {
    ok = document.execCommand('copy');
  } catch {
    ok = false;
  }
  ta.remove();
  return ok;
}

function formatPathWithTime(r: Segment): string {
  if (r.media_kind !== 'video') return r.media_path;
  const t = r.t_best ?? r.t_start;
  if (t === null || t === undefined) return r.media_path;
  return `${r.media_path} [t=${t.toFixed(1)} s]`;
}

function BoxOverlay({
  width,
  height,
  boxes,
  activeId,
}: {
  width: number;
  height: number;
  boxes: BoxInfo[];
  activeId: number | null;
}) {
  if (width <= 0 || height <= 0 || boxes.length === 0) return null;
  const fontSize = Math.max(12, Math.max(width, height) * 0.019);
  return (
    <svg
      className="box-overlay"
      viewBox={`0 0 ${width} ${height}`}
      preserveAspectRatio="none"
      aria-hidden="true"
    >
      {boxes.map((b) => {
        const [x0, y0, x1, y1] = b.box;
        if (b.box.length !== 4) return null;
        const x = Math.min(x0, x1);
        const y = Math.min(y0, y1);
        const w = Math.max(1, Math.abs(x1 - x0));
        const h = Math.max(1, Math.abs(y1 - y0));
        const isActive = b.seg_id === activeId || b.selected;
        const labelY = y > fontSize * 1.5 ? y : y + fontSize * 1.5 + 4;
        const labelX = Math.min(Math.max(2, x + fontSize * 0.25), Math.max(2, width - fontSize * 6));
        return (
          <g key={b.seg_id} className={isActive ? 'box-group is-active' : 'box-group'}>
            <rect
              x={x}
              y={y}
              width={w}
              height={h}
              className={isActive ? 'bbox bbox-active' : 'bbox'}
              vectorEffect="non-scaling-stroke"
            />
            <text
              x={labelX}
              y={labelY}
              className={isActive ? 'bbox-label bbox-label-active' : 'bbox-label'}
              fontSize={fontSize}
            >
              {b.label} {scoreLabel(b.score)}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

export default function ViewerModal({
  result,
  index,
  total,
  query,
  shareUrl,
  onClose,
  onPrev,
  onNext,
  notify,
}: Props) {
  const dialogRef = useRef<HTMLDivElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const previousFocus = useRef<HTMLElement | null>(null);

  const [frameData, setFrameData] = useState<FrameResponse | null>(null);
  const [frameLoading, setFrameLoading] = useState(true);
  const [frameError, setFrameError] = useState<string | null>(null);
  const [showAll, setShowAll] = useState(result.kind === 'frame');
  const [loopSegment, setLoopSegment] = useState(true);
  const [activeBoxId, setActiveBoxId] = useState<number | null>(result.seg_id);
  const [videoMeta, setVideoMeta] = useState<{ width: number; height: number } | null>(null);

  // Réinitialise l'état local quand on passe au résultat précédent / suivant.
  useEffect(() => {
    setFrameData(null);
    setFrameLoading(true);
    setFrameError(null);
    setShowAll(result.kind === 'frame');
    setActiveBoxId(result.seg_id);
    setVideoMeta(null);

    const ctrl = new AbortController();
    fetchFrame(result.seg_id, ctrl.signal)
      .then((data) => {
        setFrameData(data);
        setFrameLoading(false);
      })
      .catch((err: Error) => {
        if (err.name === 'AbortError') return;
        setFrameError(err.message || 'Impossible de charger les boîtes.');
        setFrameLoading(false);
      });
    return () => ctrl.abort();
  }, [result.seg_id, result.kind]);

  // Focus initial, restauration du focus et verrouillage du fond.
  useEffect(() => {
    previousFocus.current = document.activeElement as HTMLElement | null;
    closeRef.current?.focus();
    return () => {
      // Le parent retire `inert` dans son propre effet après le démontage :
      // on diffère la restauration pour que la carte redevienne focusable.
      const target = previousFocus.current;
      requestAnimationFrame(() => {
        if (target && target.isConnected) target.focus();
      });
    };
  }, []);

  // Clavier : Échap, flèches, piège de focus.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        onClose();
        return;
      }
      if (e.key === 'ArrowLeft') {
        const t = e.target as HTMLElement | null;
        if (t && (t.tagName === 'INPUT' || t.tagName === 'SELECT' || t.tagName === 'TEXTAREA')) return;
        if (index > 0) {
          e.preventDefault();
          onPrev();
        }
        return;
      }
      if (e.key === 'ArrowRight') {
        const t = e.target as HTMLElement | null;
        if (t && (t.tagName === 'INPUT' || t.tagName === 'SELECT' || t.tagName === 'TEXTAREA')) return;
        if (index < total - 1) {
          e.preventDefault();
          onNext();
        }
        return;
      }
      if (e.key === 'Tab') {
        const root = dialogRef.current;
        if (!root) return;
        const focusables = Array.from(
          root.querySelectorAll<HTMLElement>(
            'button:not([disabled]), a[href], input:not([disabled]), select:not([disabled]), video[controls], [tabindex]:not([tabindex="-1"])',
          ),
        ).filter((el) => el.offsetParent !== null);
        if (focusables.length === 0) {
          e.preventDefault();
          return;
        }
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        const active = document.activeElement;
        if (e.shiftKey && (active === first || !root.contains(active))) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && (active === last || !root.contains(active))) {
          e.preventDefault();
          first.focus();
        }
      }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [index, total, onClose, onPrev, onNext]);

  const boxes = useMemo<BoxInfo[]>(() => {
    if (frameData) return frameData.boxes;
    if (result.box && result.box.length === 4) {
      return [{
        seg_id: result.seg_id,
        label: result.label,
        score: result.det_score ?? result.score,
        box: result.box,
        selected: true,
        t_best: result.t_best,
      }];
    }
    return [];
  }, [frameData, result]);

  const selectedBox = useMemo(() => {
    if (result.kind !== 'object') return null;
    return boxes.find((b) => b.seg_id === result.seg_id) ?? boxes.find((b) => b.selected) ?? null;
  }, [boxes, result.kind, result.seg_id]);

  const visibleBoxes = useMemo(() => {
    if (showAll) return boxes;
    if (selectedBox) return [selectedBox];
    return [];
  }, [boxes, showAll, selectedBox]);

  const dims = useMemo(() => {
    if (result.media_kind === 'video') {
      if (videoMeta) return videoMeta;
      const w = result.width ?? frameData?.width ?? 0;
      const h = result.height ?? frameData?.height ?? 0;
      return w > 0 && h > 0 ? { width: w, height: h } : null;
    }
    const w = frameData?.width ?? result.width ?? 0;
    const h = frameData?.height ?? result.height ?? 0;
    return w > 0 && h > 0 ? { width: w, height: h } : null;
  }, [frameData, result.height, result.media_kind, result.width, videoMeta]);

  const bounds = useMemo(() => {
    const t0raw = result.t_start ?? result.t_best ?? 0;
    const t1raw = result.t_end ?? result.t_best ?? t0raw;
    const duration = videoRef.current?.duration && Number.isFinite(videoRef.current.duration)
      ? videoRef.current.duration
      : (result.duration ?? 0);
    let start = Math.max(0, t0raw);
    let end = Math.max(start, t1raw);
    if (end - start < 0.25) {
      const mid = (start + end) / 2;
      start = Math.max(0, mid - 1.5);
      end = mid + 1.5;
      if (duration > 0) end = Math.min(end, Math.max(0, duration - 0.05));
    } else {
      start = Math.max(0, start - 0.25);
      end = end + 0.25;
      if (duration > 0) end = Math.min(end, Math.max(0, duration - 0.05));
    }
    return { start, end: Math.max(start + 0.1, end) };
  }, [result.duration, result.t_best, result.t_end, result.t_start]);

  const playSegment = useCallback(() => {
    const v = videoRef.current;
    if (!v) return;
    try {
      v.currentTime = bounds.start;
    } catch {
      /* métadonnées pas encore prêtes */
    }
    void v.play().catch(() => notify('Lecture impossible dans ce navigateur.'));
  }, [bounds, notify]);

  const onLoadedMetadata = (e: React.SyntheticEvent<HTMLVideoElement>) => {
    const v = e.currentTarget;
    if (v.videoWidth && v.videoHeight) {
      setVideoMeta({ width: v.videoWidth, height: v.videoHeight });
    }
    const target = result.t_best ?? result.t_start ?? 0;
    const maxT = Number.isFinite(v.duration) ? Math.max(0, v.duration - 0.05) : target;
    try {
      v.currentTime = Math.min(Math.max(0, target), maxT);
    } catch {
      /* ignoré */
    }
  };

  const onPlay = (e: React.SyntheticEvent<HTMLVideoElement>) => {
    const v = e.currentTarget;
    if (v.currentTime < bounds.start - 0.2 || v.currentTime >= bounds.end - 0.05) {
      try {
        v.currentTime = bounds.start;
      } catch {
        /* ignoré */
      }
    }
  };

  const onTimeUpdate = (e: React.SyntheticEvent<HTMLVideoElement>) => {
    const v = e.currentTarget;
    if (v.currentTime >= bounds.end) {
      if (loopSegment) {
        try {
          v.currentTime = bounds.start;
          if (v.paused) void v.play().catch(() => undefined);
        } catch {
          /* ignoré */
        }
      } else {
        v.pause();
        try {
          v.currentTime = bounds.end;
        } catch {
          /* ignoré */
        }
      }
    }
  };

  const doCopy = async (text: string, okMessage: string) => {
    const ok = await copyText(text);
    notify(ok ? okMessage : 'Copie impossible : sélectionnez le texte manuellement.');
  };

  const isVideo = result.media_kind === 'video';
  const title = result.kind === 'frame'
    ? (isVideo ? 'Scène vidéo' : 'Scène entière')
    : result.label;
  const shareLink = shareUrl(result.seg_id);

  return (
    <div className="viewer-backdrop" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div
        className="viewer"
        role="dialog"
        aria-modal="true"
        aria-labelledby="viewer-title"
        ref={dialogRef}
        tabIndex={-1}
      >
        <header className="viewer-head">
          <div className="viewer-nav">
            <button type="button" className="icon-btn" onClick={onPrev} disabled={index === 0} aria-label="Résultat précédent" title="Précédent (←)">
              <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M15 5l-7 7 7 7" /></svg>
            </button>
            <button type="button" className="icon-btn" onClick={onNext} disabled={index === total - 1} aria-label="Résultat suivant" title="Suivant (→)">
              <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M9 5l7 7-7 7" /></svg>
            </button>
            <span className="viewer-counter">Résultat {index + 1} sur {total}</span>
            {query && <span className="viewer-query" title={query}>« {query} »</span>}
          </div>
          <button type="button" className="icon-btn close-btn" ref={closeRef} onClick={onClose} aria-label="Fermer la visionneuse" title="Fermer (Échap)">
            <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M6 6l12 12M18 6L6 18" /></svg>
          </button>
        </header>

        <div className="viewer-body">
          <div className="viewer-stage">
            <div className="media-frame">
              {isVideo ? (
                <video
                  key={result.seg_id}
                  ref={videoRef}
                  className="viewer-media"
                  src={mediaUrl(result.media_id)}
                  controls
                  playsInline
                  preload="metadata"
                  onLoadedMetadata={onLoadedMetadata}
                  onPlay={onPlay}
                  onTimeUpdate={onTimeUpdate}
                />
              ) : (
                <img
                  key={result.seg_id}
                  className="viewer-media"
                  src={mediaUrl(result.media_id)}
                  alt={`Média ${baseName(result.media_path)}`}
                />
              )}
              {dims && <BoxOverlay width={dims.width} height={dims.height} boxes={visibleBoxes} activeId={activeBoxId} />}
            </div>
            {frameLoading && (
              <p className="viewer-note" role="status">Chargement des boîtes englobantes…</p>
            )}
            {frameError && (
              <p className="viewer-note error-note" role="alert">Boîtes indisponibles : {frameError}</p>
            )}
            {isVideo && (
              <div className="video-controls">
                <button type="button" className="secondary-btn" onClick={playSegment}>
                  <svg viewBox="0 0 12 12" width="11" height="11" aria-hidden="true"><path d="M3 2l7 4-7 4z" fill="currentColor" /></svg>
                  Lire le segment
                </button>
                <label className="check-inline">
                  <input type="checkbox" checked={loopSegment} onChange={(e) => setLoopSegment(e.target.checked)} />
                  Boucle dans le segment
                </label>
                <span className="video-bounds">
                  {result.t_start !== null && result.t_end !== null && Math.abs(result.t_end - result.t_start) >= 0.05
                    ? `Extrait ${formatClock(result.t_start)} → ${formatClock(result.t_end)}`
                    : `Instant ${formatExactTime(result.t_best ?? result.t_start)}`}
                </span>
              </div>
            )}
          </div>

          <aside className="inspector" aria-label="Informations sur le résultat">
            <div className="inspector-title-row">
              <div>
                <p className="inspector-kicker">{result.kind === 'frame' ? (isVideo ? 'Scène vidéo' : 'Scène entière') : `Objet · ${result.space === 'object' ? 'détecté' : 'scène'}`}</p>
                <h2 id="viewer-title">{title}</h2>
              </div>
              <span className="score-pill" title="Score de similarité cosinus">{scoreLabel(result.score)}</span>
            </div>
            <p className="inspector-path" title={result.media_path}>{baseName(result.media_path)}</p>

            <dl className="inspector-meta">
              <div><dt>Type</dt><dd>{isVideo ? 'Vidéo' : 'Image'}</dd></div>
              <div><dt>Temps</dt><dd>{isVideo ? (result.t_start !== null && result.t_end !== null && Math.abs(result.t_end - result.t_start) >= 0.05 ? `${formatClock(result.t_start)} – ${formatClock(result.t_end)} · meilleur ${formatClock(result.t_best)}` : `Instant ${formatExactTime(result.t_best ?? result.t_start)}`) : 'Image fixe'}</dd></div>
              <div><dt>Score de similarité</dt><dd>{scoreLabel(result.score)}</dd></div>
              <div><dt>Boîte sélectionnée</dt><dd>{selectedBox ? `${selectedBox.label} · ${selectedBox.score.toFixed(2)}` : result.kind === 'frame' ? 'Frame entière' : '—'}</dd></div>
            </dl>

            <div className="boxes-head">
              <h3>Boîtes de la frame <span className="count-tag">{boxes.length}</span></h3>
              <label className="check-inline">
                <input type="checkbox" checked={showAll} onChange={(e) => setShowAll(e.target.checked)} disabled={boxes.length === 0} />
                Toutes les boîtes
              </label>
            </div>
            {boxes.length === 0 && !frameLoading && (
              <p className="inspector-empty">Aucune boîte d’objet détectée sur cette frame.</p>
            )}
            {boxes.length > 0 && (
              <ul className="box-list">
                {boxes.map((b) => {
                  const active = b.seg_id === activeBoxId || b.seg_id === result.seg_id;
                  return (
                    <li key={b.seg_id}>
                      <button
                        type="button"
                        className={`box-row${active ? ' is-active' : ''}`}
                        onClick={() => {
                          setActiveBoxId(b.seg_id);
                          if (!showAll && b.seg_id !== result.seg_id) setShowAll(true);
                        }}
                        aria-pressed={active}
                      >
                        <span className="box-swatch" aria-hidden="true" />
                        <span className="box-label">{b.label}</span>
                        <span className="box-score">{b.score.toFixed(2)}</span>
                        {b.seg_id === result.seg_id && <span className="box-tag">sélection</span>}
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}

            <div className="inspector-actions">
              <button type="button" className="secondary-btn" onClick={() => void doCopy(shareLink, 'Lien copié dans le presse-papiers.')}>
                Copier le lien
              </button>
              <button type="button" className="secondary-btn" onClick={() => void doCopy(formatPathWithTime(result), 'Chemin copié dans le presse-papiers.')}>
                Copier le chemin
              </button>
              <a className="secondary-btn" href={mediaUrl(result.media_id)} target="_blank" rel="noopener noreferrer">
                Ouvrir le média
              </a>
            </div>
          </aside>
        </div>
      </div>
    </div>
  );
}
