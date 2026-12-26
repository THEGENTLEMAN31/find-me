import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { fetchStats, searchMedia } from './api';
import FilterBar from './components/FilterBar';
import ResultCard from './components/ResultCard';
import SearchConsole from './components/SearchConsole';
import ViewerModal from './components/ViewerModal';
import { criteriaFromLocation, criteriaToSearch } from './url';
import type { SearchCriteria, SearchResponse, SearchFilters, Stats } from './types';

type Status = 'idle' | 'loading' | 'success' | 'error';

export default function App() {
  const initialRef = useRef(criteriaFromLocation(window.location.search));
  const [criteria, setCriteria] = useState<SearchCriteria>(initialRef.current.criteria);
  const [draft, setDraft] = useState(initialRef.current.criteria.q);
  const [status, setStatus] = useState<Status>('idle');
  const [data, setData] = useState<SearchResponse | null>(null);
  const [error, setError] = useState('');
  const [stats, setStats] = useState<Stats | null>(null);
  const [statsError, setStatsError] = useState(false);
  const [selectedIndex, setSelectedIndex] = useState<number | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [segTick, setSegTick] = useState(0);

  const pendingSeg = useRef<number | null>(initialRef.current.seg);
  const shouldScroll = useRef(false);
  const toastTimer = useRef<number | null>(null);

  const notify = useCallback((message: string) => {
    setToast(message);
    if (toastTimer.current !== null) window.clearTimeout(toastTimer.current);
    toastTimer.current = window.setTimeout(() => setToast(null), 3200);
  }, []);

  useEffect(() => () => {
    if (toastTimer.current !== null) window.clearTimeout(toastTimer.current);
  }, []);

  useEffect(() => {
    const ctrl = new AbortController();
    fetchStats(ctrl.signal)
      .then((s) => setStats(s))
      .catch((err: Error) => {
        if (err.name !== 'AbortError') setStatsError(true);
      });
    return () => ctrl.abort();
  }, []);

  const updateUrl = useCallback((next: SearchCriteria, seg: number | null, mode: 'push' | 'replace') => {
    const url = criteriaToSearch(next, seg);
    const current = window.location.pathname + window.location.search;
    if (url !== current) window.history[mode === 'push' ? 'pushState' : 'replaceState']({}, '', url);
  }, []);

  const applyCriteria = useCallback((next: SearchCriteria) => {
    setCriteria(next);
    setSelectedIndex(null);
    pendingSeg.current = null;
    updateUrl(next, null, 'push');
  }, [updateUrl]);

  const submit = useCallback(() => {
    const q = draft.trim();
    if (!q) return;
    const next = { ...criteria, q };
    shouldScroll.current = true;
    applyCriteria(next);
  }, [applyCriteria, criteria, draft]);

  const pickExample = useCallback((text: string) => {
    setDraft(text);
    shouldScroll.current = true;
    applyCriteria({ ...criteria, q: text });
  }, [applyCriteria, criteria]);

  const changeFilters = useCallback((patch: Partial<SearchFilters>) => {
    applyCriteria({ ...criteria, ...patch });
  }, [applyCriteria, criteria]);

  const resetFilters = useCallback(() => {
    applyCriteria({ ...criteria, media: 'all', space: 'all', label: '', sort: 'relevance', top: 24 });
  }, [applyCriteria, criteria]);

  // Recherche : annule la requête précédente si les critères changent.
  useEffect(() => {
    if (!criteria.q) {
      setStatus('idle');
      setData(null);
      setError('');
      return;
    }
    const ctrl = new AbortController();
    setStatus('loading');
    setError('');
    searchMedia(criteria, ctrl.signal)
      .then((res) => {
        setData(res);
        setStatus('success');
      })
      .catch((err: Error) => {
        if (err.name === 'AbortError') return;
        setError(err.message || 'La recherche a échoué.');
        setStatus('error');
      });
    return () => ctrl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [criteria.q, criteria.media, criteria.space, criteria.label, criteria.sort, criteria.top, reloadKey]);

  useEffect(() => {
    document.title = criteria.q ? `${criteria.q} — Find-me` : 'Find-me — recherche visuelle locale';
  }, [criteria.q]);

  // Lien profond ?seg=… : ouvre le résultat demandé quand les données sont prêtes.
  useEffect(() => {
    if (pendingSeg.current === null || status !== 'success' || !data) return;
    if (data.query !== criteria.q) return;
    const idx = data.results.findIndex((r) => r.seg_id === pendingSeg.current);
    pendingSeg.current = null;
    if (idx >= 0) setSelectedIndex(idx);
  }, [data, status, criteria.q, segTick]);

  // Défile vers les résultats après une recherche lancée par l'utilisateur.
  useEffect(() => {
    if (status !== 'success' || !shouldScroll.current) return;
    shouldScroll.current = false;
    const el = document.getElementById('results-top');
    if (el) {
      const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      el.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' });
    }
  }, [status]);

  // Navigation navigateur (précédent / suivant).
  useEffect(() => {
    const onPop = () => {
      const parsed = criteriaFromLocation(window.location.search);
      setDraft(parsed.criteria.q);
      setCriteria(parsed.criteria);
      pendingSeg.current = parsed.seg;
      if (parsed.seg === null || !parsed.criteria.q) setSelectedIndex(null);
      setSegTick((n) => n + 1);
    };
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, []);

  // Fond inerte et défilement bloqué quand la visionneuse est ouverte.
  useEffect(() => {
    const page = document.getElementById('page');
    if (selectedIndex !== null) {
      page?.setAttribute('inert', '');
      document.body.classList.add('modal-open');
    } else {
      page?.removeAttribute('inert');
      document.body.classList.remove('modal-open');
    }
    return () => {
      page?.removeAttribute('inert');
      document.body.classList.remove('modal-open');
    };
  }, [selectedIndex]);

  const results = data?.results ?? [];
  const selectedResult = selectedIndex !== null ? results[selectedIndex] ?? null : null;

  const openResult = useCallback((idx: number) => {
    setSelectedIndex(idx);
    const r = results[idx];
    if (r) updateUrl(criteria, r.seg_id, 'replace');
  }, [criteria, results, updateUrl]);

  const closeResult = useCallback(() => {
    setSelectedIndex(null);
    updateUrl(criteria, null, 'replace');
  }, [criteria, updateUrl]);

  const prevResult = useCallback(() => {
    setSelectedIndex((cur) => {
      if (cur === null || cur <= 0) return cur;
      const next = cur - 1;
      const r = results[next];
      if (r) updateUrl(criteria, r.seg_id, 'replace');
      return next;
    });
  }, [criteria, results, updateUrl]);

  const nextResult = useCallback(() => {
    setSelectedIndex((cur) => {
      if (cur === null || cur >= results.length - 1) return cur;
      const next = cur + 1;
      const r = results[next];
      if (r) updateUrl(criteria, r.seg_id, 'replace');
      return next;
    });
  }, [criteria, results, updateUrl]);

  const shareUrl = useCallback((segId: number) => {
    return `${window.location.origin}${criteriaToSearch(criteria, segId)}`;
  }, [criteria]);

  const hasSearched = criteria.q !== '';
  const hasActiveFilters =
    criteria.media !== 'all' || criteria.space !== 'all' || criteria.label !== '' ||
    criteria.sort !== 'relevance' || criteria.top !== 24 || draft !== criteria.q;

  const retry = useCallback(() => setReloadKey((k) => k + 1), []);

  return (
    <>
      <div id="page">
        <a className="skip-link" href="#q">Aller à la recherche</a>
        <header className="topbar">
          <a className="brand" href="/" aria-label="Find-me, accueil" onClick={(e) => {
            e.preventDefault();
            setDraft('');
            applyCriteria({ ...criteria, q: '', media: 'all', space: 'all', label: '', sort: 'relevance', top: 24 });
            window.scrollTo({ top: 0 });
          }}>
            <span className="brand-mark" aria-hidden="true">
              <svg viewBox="0 0 28 28" width="26" height="26" fill="none">
                <rect x="1.5" y="4" width="25" height="20" rx="4" stroke="currentColor" strokeWidth="1.8" />
                <circle cx="13" cy="14" r="4.5" stroke="currentColor" strokeWidth="1.8" />
                <path d="M16.3 17.3L20 21" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
                <circle cx="22" cy="8" r="1.3" fill="currentColor" />
              </svg>
            </span>
            <span className="brand-word">find<span className="brand-dot">·</span>me</span>
          </a>
          <div className="topbar-meta">
            {stats && (
              <span className="stat-inline">
                {stats.media} médias <span className="stat-sep" aria-hidden="true">/</span> {stats.segments.toLocaleString('fr-FR')} segments
              </span>
            )}
            {statsError && <span className="stat-inline">Index local</span>}
            <span className="local-pill" title="Aucune requête ne quitte cette machine">
              <span className="local-dot" aria-hidden="true" />
              100 % local
            </span>
          </div>
        </header>

        <main className={hasSearched ? 'main main-results' : 'main'}>
          <section className={`hero${hasSearched ? ' hero-compact' : ''}`} aria-labelledby="hero-title">
            {!hasSearched && (
              <div className="hero-copy">
                <p className="hero-kicker">Recherche visuelle locale · images et vidéos</p>
                <h1 id="hero-title"><span className="hero-line-1">Décrivez la scène.</span><span className="hero-line-2">Retrouvez le plan.</span></h1>
                <p className="hero-lede">
                  Find-me parcourt vos photos et vos vidéos, repère les objets et les lieux,
                  puis vous conduit au bon instant. Tout se passe sur cette machine : aucune
                  requête ne part sur Internet.
                </p>
                <div className="hero-notes">
                  <span>Français ou anglais</span>
                  <span>Images et vidéos</span>
                  <span>Sans clé ni compte</span>
                </div>
              </div>
            )}
            {hasSearched && <h1 id="hero-title" className="sr-only">Recherche Find-me</h1>}
            <SearchConsole
              draft={draft}
              onDraft={setDraft}
              onSubmit={submit}
              onExample={pickExample}
              busy={status === 'loading'}
              compact={hasSearched}
              stats={stats}
            />
          </section>

          {!hasSearched && (
            <section className="landing-strip" aria-label="Fonctionnement de la recherche locale">
              <div className="strip-item">
                <span className="strip-index" aria-hidden="true">01</span>
                <h2>Décrire</h2>
                <p>Une phrase simple en français : un objet, une couleur, une action ou une ambiance.</p>
              </div>
              <div className="strip-item">
                <span className="strip-index" aria-hidden="true">02</span>
                <h2>Repérer</h2>
                <p>L’index associe chaque image et chaque extrait vidéo à une signature visuelle, avec les objets détectés.</p>
              </div>
              <div className="strip-item">
                <span className="strip-index" aria-hidden="true">03</span>
                <h2>Visionner</h2>
                <p>Ouvrez un résultat pour voir la boîte englobante, sauter au bon moment et copier le lien ou le chemin.</p>
              </div>
            </section>
          )}

          {hasSearched && (
            <section className="results-section" aria-labelledby="results-title">
              <div className="results-top" id="results-top">
                <div className="results-heading">
                  <p className="section-kicker">Résultats</p>
                  <h2 id="results-title">
                    {status === 'loading' && 'Recherche en cours…'}
                    {status === 'error' && 'La recherche n’a pas abouti'}
                    {status === 'success' && data && (
                      <>
                        {data.count === 0 ? 'Aucun résultat' : `${data.count} résultat${data.count > 1 ? 's' : ''}`}
                        <span className="for-query"> pour « {data.query} »</span>
                      </>
                    )}
                  </h2>
                  <p className="results-sub" aria-live="polite" aria-atomic="true">
                    {status === 'loading' && 'Comparaison de la requête avec l’index local.'}
                    {status === 'success' && data && (
                      <>
                        {data.total > data.count ? `${data.total.toLocaleString('fr-FR')} segments correspondent, les ${data.count} meilleurs sont affichés.` : `${data.total.toLocaleString('fr-FR')} segment${data.total > 1 ? 's' : ''} correspond${data.total > 1 ? 'ent' : ''}.`}
                        {' '}Recherche en {Math.round(data.ms)} ms.
                        {data.expansions.length > 1 && <> Variante anglaise combinée : « {data.expansions[1]} ».</>}
                      </>
                    )}
                    {status === 'error' && 'Le serveur local n’a pas renvoyé de résultats.'}
                  </p>
                </div>
                {status === 'success' && data && data.count > 0 && (
                  <button
                    type="button"
                    className="text-btn clear-search"
                    onClick={() => {
                      setDraft('');
                      applyCriteria({ q: '', media: 'all', space: 'all', label: '', sort: 'relevance', top: 24 });
                      window.scrollTo({ top: 0 });
                    }}
                  >
                    Effacer la recherche
                  </button>
                )}
              </div>

              <FilterBar
                criteria={criteria}
                labels={stats?.labels ?? []}
                disabled={status === 'loading'}
                onChange={changeFilters}
                onReset={resetFilters}
              />

              {status === 'success' && data && data.count > 0 && data.confidence.level === 'low' && (
                <div className="confidence-banner" role="status">
                  <span className="confidence-mark" aria-hidden="true">≈</span>
                  <div>
                    <p className="confidence-title">Correspondance ténue</p>
                    <p className="confidence-copy">
                      Le meilleur score ({data.confidence.top_score !== null
                        ? data.confidence.top_score.toFixed(3)
                        : '—'}) reste bas pour cette recherche
                      {' '}(repère indicatif {data.confidence.threshold.toFixed(3)}).
                      L’index ne contient peut-être pas exactement cette scène : vérifiez les
                      résultats ou essayez une description plus simple.
                    </p>
                  </div>
                </div>
              )}

              {status === 'loading' && (
                <>
                  <div className="progress" role="progressbar" aria-label="Recherche en cours">
                    <span className="progress-bar" />
                  </div>
                  <div className="grid skeleton-grid" aria-hidden="true">
                    {Array.from({ length: 8 }).map((_, i) => (
                      <div className="skeleton-card" key={i}>
                        <div className="skeleton-thumb" />
                        <div className="skeleton-line" />
                        <div className="skeleton-line short" />
                      </div>
                    ))}
                  </div>
                </>
              )}

              {status === 'error' && (
                <div className="state-panel error-panel" role="alert">
                  <span className="state-mark" aria-hidden="true">!</span>
                  <h3>Impossible de terminer la recherche</h3>
                  <p>{error || 'Le serveur local est peut-être indisponible.'}</p>
                  <button type="button" className="secondary-btn" onClick={retry}>Réessayer</button>
                </div>
              )}

              {status === 'success' && data && data.count === 0 && (
                <div className="state-panel">
                  <span className="state-mark" aria-hidden="true">∅</span>
                  <h3>Aucun résultat pour « {data.query} »</h3>
                  <p>
                    {hasActiveFilters
                      ? 'Essayez d’élargir les filtres ou de reformuler la scène en quelques mots.'
                      : 'Essayez une description plus courte, un objet ou une action plus générale.'}
                  </p>
                  <div className="state-actions">
                    {hasActiveFilters && (
                      <button type="button" className="secondary-btn" onClick={resetFilters}>Effacer les filtres</button>
                    )}
                    <button type="button" className="secondary-btn" onClick={() => pickExample('un chien')}>Essayer « un chien »</button>
                  </div>
                </div>
              )}

              {status === 'success' && data && data.count > 0 && (
                <div className="grid" role="list" aria-label="Résultats de recherche">
                  {data.results.map((r, i) => (
                    <div role="listitem" key={r.seg_id}>
                      <ResultCard result={r} rank={i + 1} onOpen={(rank) => openResult(rank - 1)} />
                    </div>
                  ))}
                </div>
              )}
            </section>
          )}
        </main>

        <footer className="footer">
          <span>Find-me · recherche visuelle 100 % locale</span>
          <span className="footer-meta">
            {stats ? `${stats.images} images · ${stats.videos} vidéos · index SQLite ${stats.size_mb.toLocaleString('fr-FR', { maximumFractionDigits: 1 })} Mo` : 'Index SQLite local'}
          </span>
        </footer>
      </div>

      {selectedResult && selectedIndex !== null && data && (
        <ViewerModal
          result={selectedResult}
          index={selectedIndex}
          total={results.length}
          query={data.query}
          shareUrl={shareUrl}
          onClose={closeResult}
          onPrev={prevResult}
          onNext={nextResult}
          notify={notify}
        />
      )}

      <div className={`toast${toast ? ' is-visible' : ''}`} role="status" aria-live="polite">
        {toast}
      </div>
    </>
  );
}
