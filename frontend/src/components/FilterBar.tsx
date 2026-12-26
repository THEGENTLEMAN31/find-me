import type { LabelFacet, SearchCriteria, SearchFilters } from '../types';

interface Props {
  criteria: SearchCriteria;
  labels: LabelFacet[];
  disabled: boolean;
  onChange: (patch: Partial<SearchFilters>) => void;
  onReset: () => void;
}

export default function FilterBar({ criteria, labels, disabled, onChange, onReset }: Props) {
  const hasActiveFilters =
    criteria.media !== 'all' || criteria.space !== 'all' || criteria.label !== '' ||
    criteria.sort !== 'relevance' || criteria.top !== 24;
  const facetLabels = labels.slice(0, 10);
  const labelMissing = criteria.label && !facetLabels.some((l) => l.id === criteria.label);

  return (
    <div className="filter-bar" role="group" aria-label="Filtres et tri des résultats">
      <div className="filter-fields">
        <label className="field">
          <span>Type de média</span>
          <select value={criteria.media} disabled={disabled} onChange={(e) => onChange({ media: e.target.value as SearchFilters['media'] })}>
            <option value="all">Images et vidéos</option>
            <option value="image">Images seules</option>
            <option value="video">Vidéos seules</option>
          </select>
        </label>
        <label className="field">
          <span>Espace indexé</span>
          <select value={criteria.space} disabled={disabled} onChange={(e) => onChange({ space: e.target.value as SearchFilters['space'] })}>
            <option value="all">Objets et scènes</option>
            <option value="object">Objets détectés</option>
            <option value="frame">Scènes entières</option>
          </select>
        </label>
        <label className="field">
          <span>Objet détecté</span>
          <select value={criteria.label} disabled={disabled} onChange={(e) => onChange({ label: e.target.value })}>
            <option value="">Tous les libellés</option>
            {labelMissing && <option value={criteria.label}>{criteria.label} (actif)</option>}
            {facetLabels.map((l) => (
              <option key={l.id} value={l.id}>{l.id} · {l.count}</option>
            ))}
          </select>
        </label>
        <label className="field">
          <span>Tri</span>
          <select value={criteria.sort} disabled={disabled} onChange={(e) => onChange({ sort: e.target.value as SearchFilters['sort'] })}>
            <option value="relevance">Pertinence</option>
            <option value="recent">Ajout récent</option>
            <option value="name">Nom du média</option>
          </select>
        </label>
        <label className="field field-top">
          <span>Résultats</span>
          <select value={criteria.top} disabled={disabled} onChange={(e) => onChange({ top: Number(e.target.value) })}>
            <option value={12}>12</option>
            <option value={24}>24</option>
            <option value={48}>48</option>
            <option value={100}>100</option>
          </select>
        </label>
        {hasActiveFilters && (
          <button type="button" className="text-btn reset-btn" onClick={onReset} disabled={disabled}>
            Réinitialiser
          </button>
        )}
      </div>
      {facetLabels.length > 0 && (
        <div className="facets" role="group" aria-label="Facettes d’objets détectés">
          <span className="facets-label">Facettes</span>
          <div className="facet-list">
            {facetLabels.map((l) => (
              <button
                key={l.id}
                type="button"
                className={`facet-chip${criteria.label === l.id ? ' is-active' : ''}`}
                aria-pressed={criteria.label === l.id}
                disabled={disabled}
                onClick={() => onChange({ label: criteria.label === l.id ? '' : l.id })}
              >
                {l.id} <span className="facet-count">{l.count}</span>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
