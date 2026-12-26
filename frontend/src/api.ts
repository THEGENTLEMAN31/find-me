import type { FrameResponse, SearchCriteria, SearchResponse, Stats } from './types';

export const DEFAULT_CRITERIA: SearchCriteria = {
  q: '',
  media: 'all',
  space: 'all',
  label: '',
  sort: 'relevance',
  top: 24,
};

async function readError(res: Response): Promise<string> {
  try {
    const data = (await res.json()) as { error?: string };
    if (data && typeof data.error === 'string') return data.error;
  } catch {
    /* réponse non JSON */
  }
  return `Le serveur local a répondu ${res.status}.`;
}

async function getJson<T>(url: string, signal?: AbortSignal): Promise<T> {
  let res: Response;
  try {
    res = await fetch(url, { signal, headers: { Accept: 'application/json' } });
  } catch (err) {
    if ((err as Error).name === 'AbortError') throw err;
    throw new Error('Impossible de joindre le serveur local. Vérifiez qu’il est démarré.');
  }
  if (!res.ok) throw new Error(await readError(res));
  return (await res.json()) as T;
}

export function fetchStats(signal?: AbortSignal): Promise<Stats> {
  return getJson<Stats>('/api/stats', signal);
}

export function searchMedia(criteria: SearchCriteria, signal?: AbortSignal): Promise<SearchResponse> {
  const params = new URLSearchParams();
  params.set('q', criteria.q);
  params.set('top', String(criteria.top));
  params.set('media', criteria.media);
  params.set('space', criteria.space);
  params.set('sort', criteria.sort);
  if (criteria.label) params.set('label', criteria.label);
  return getJson<SearchResponse>(`/api/search?${params.toString()}`, signal);
}

export function fetchFrame(segId: number, signal?: AbortSignal): Promise<FrameResponse> {
  return getJson<FrameResponse>(`/api/frame/${segId}`, signal);
}

export const mediaUrl = (mediaId: number) => `/media/${mediaId}`;
export const cropUrl = (segId: number) => `/crop/${segId}`;
