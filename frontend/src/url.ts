import { DEFAULT_CRITERIA } from './api';
import type { SearchCriteria } from './types';

const TOPS = new Set([12, 24, 48, 100]);

export function criteriaFromLocation(search: string): { criteria: SearchCriteria; seg: number | null } {
  const p = new URLSearchParams(search);
  const q = (p.get('q') ?? '').slice(0, 300).trim();
  const media = p.get('media');
  const space = p.get('space');
  const sort = p.get('sort');
  const topNum = Number(p.get('top'));
  const segRaw = Number(p.get('seg'));
  return {
    criteria: {
      q,
      media: media === 'image' || media === 'video' ? media : 'all',
      space: space === 'object' || space === 'frame' ? space : 'all',
      label: (p.get('label') ?? '').trim().slice(0, 80),
      sort: sort === 'recent' || sort === 'name' ? sort : 'relevance',
      top: TOPS.has(topNum) ? topNum : DEFAULT_CRITERIA.top,
    },
    seg: Number.isInteger(segRaw) && segRaw > 0 ? segRaw : null,
  };
}

export function criteriaToSearch(criteria: SearchCriteria, seg?: number | null): string {
  const p = new URLSearchParams();
  if (criteria.q) p.set('q', criteria.q);
  if (criteria.media !== 'all') p.set('media', criteria.media);
  if (criteria.space !== 'all') p.set('space', criteria.space);
  if (criteria.label) p.set('label', criteria.label);
  if (criteria.sort !== 'relevance') p.set('sort', criteria.sort);
  if (criteria.top !== DEFAULT_CRITERIA.top) p.set('top', String(criteria.top));
  if (seg) p.set('seg', String(seg));
  const s = p.toString();
  return s ? `/?${s}` : '/';
}
