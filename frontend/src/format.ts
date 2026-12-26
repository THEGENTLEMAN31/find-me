import type { Segment } from './types';

export function baseName(path: string): string {
  const parts = path.split('/');
  return parts[parts.length - 1] ?? path;
}

export function formatClock(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds)) return '—';
  const s = Math.max(0, seconds);
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = Math.floor(s % 60);
  const pad = (n: number) => String(n).padStart(2, '0');
  return h > 0 ? `${h}:${pad(m)}:${pad(sec)}` : `${m}:${pad(sec)}`;
}

export function formatExactTime(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds)) return '—';
  return `${seconds.toFixed(1)} s`;
}

export function segmentTimeLabel(r: Segment): string {
  if (r.media_kind === 'image') return 'Image fixe';
  const a = r.t_start ?? r.t_best;
  const b = r.t_end ?? r.t_best;
  if (a === null || b === null) return 'Vidéo';
  if (Math.abs(b - a) < 0.05) return formatClock(r.t_best ?? a);
  return `${formatClock(a)} – ${formatClock(b)}`;
}

export function formatCount(n: number): string {
  return new Intl.NumberFormat('fr-FR').format(n);
}

export function formatMegabytes(mb: number): string {
  return `${new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 1 }).format(mb)} Mo`;
}

export function scoreLabel(score: number): string {
  return score.toFixed(3);
}
