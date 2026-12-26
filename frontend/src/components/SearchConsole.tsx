import { useEffect, useRef } from 'react';
import type { Stats } from '../types';

const EXAMPLES = [
  'un tramway rouge',
  'un chat sous un parapluie',
  'des vélos attachés à une grille',
  'un marché aux fleurs',
  'un train qui traverse un passage à niveau',
];

interface Props {
  draft: string;
  onDraft: (value: string) => void;
  onSubmit: () => void;
  onExample: (text: string) => void;
  busy: boolean;
  compact: boolean;
  stats: Stats | null;
}

export default function SearchConsole({ draft, onDraft, onSubmit, onExample, busy, compact, stats }: Props) {
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== '/' || e.metaKey || e.ctrlKey || e.altKey) return;
      const t = e.target as HTMLElement | null;
      if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT' || t.isContentEditable)) return;
      e.preventDefault();
      inputRef.current?.focus();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    onSubmit();
  };

  return (
    <section className={`console${compact ? ' console-compact' : ''}`} aria-labelledby="console-title">
      <div className="console-head">
        <span className="console-lamp" aria-hidden="true" />
        <h2 id="console-title" className="console-title">
          {compact ? 'Nouvelle recherche' : 'Table de projection'}
        </h2>
        {!compact && stats && (
          <span className="console-meta">
            {stats.images} images · {stats.videos} vidéos · {stats.segments.toLocaleString('fr-FR')} segments
          </span>
        )}
      </div>
      <form className="search-form" role="search" onSubmit={submit} autoComplete="off">
        <label className="sr-only" htmlFor="q">Décrire la scène à retrouver</label>
        <span className="search-glyph" aria-hidden="true">
          <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
            <circle cx="10.5" cy="10.5" r="6.5" />
            <path d="M16 16l4.5 4.5" />
          </svg>
        </span>
        <input
          ref={inputRef}
          id="q"
          name="q"
          type="search"
          value={draft}
          onChange={(e) => onDraft(e.target.value)}
          maxLength={300}
          enterKeyHint="search"
          placeholder="Ex. une femme en robe rouge devant un marché…"
          aria-describedby="search-hint"
          autoFocus={!compact}
        />
        <button type="submit" className="primary-btn" disabled={busy || !draft.trim()}>
          {busy ? 'Recherche…' : 'Rechercher'}
        </button>
      </form>
      <p id="search-hint" className="search-hint">
        Décrivez un objet, une scène ou une action en français. <kbd>/</kbd> ramène au champ de recherche.
      </p>
      {!compact && (
        <div className="examples" role="group" aria-label="Exemples de recherche">
          <span className="examples-label">Ou essayez</span>
          <div className="examples-list">
            {EXAMPLES.map((ex) => (
              <button key={ex} type="button" className="example-chip" onClick={() => onExample(ex)}>
                {ex}
              </button>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
