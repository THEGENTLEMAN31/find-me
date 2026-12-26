import { useState } from 'react';
import type { Segment } from '../types';
import { cropUrl } from '../api';
import { baseName, segmentTimeLabel, scoreLabel } from '../format';

interface Props {
  result: Segment;
  rank: number;
  onOpen: (rank: number) => void;
  cardRef?: (el: HTMLButtonElement | null) => void;
}

export default function ResultCard({ result, rank, onOpen, cardRef }: Props) {
  const [failed, setFailed] = useState(false);
  const label = result.kind === 'frame' ? 'scène' : result.label;
  const spaceLabel = result.space === 'frame' ? 'scène' : 'objet';

  return (
    <button
      type="button"
      className="result-card"
      ref={cardRef}
      onClick={() => onOpen(rank)}
      aria-label={`Résultat ${rank} : ${label}, ${baseName(result.media_path)}, ${segmentTimeLabel(result)}. Ouvrir dans la visionneuse.`}
    >
      <span className="card-thumb">
        {failed ? (
          <span className="thumb-fallback" aria-hidden="true">
            {result.media_kind === 'video' ? '▶' : '▣'}
          </span>
        ) : (
          <img
            src={cropUrl(result.seg_id)}
            alt=""
            loading="lazy"
            decoding="async"
            onError={() => setFailed(true)}
          />
        )}
        <span className="card-badge card-badge-space">{spaceLabel}</span>
        <span className="card-badge card-badge-score" title="Score de similarité">{scoreLabel(result.score)}</span>
        {result.media_kind === 'video' && (
          <span className="card-badge card-badge-time">
            <svg viewBox="0 0 12 12" width="10" height="10" aria-hidden="true"><path d="M3 2l7 4-7 4z" fill="currentColor" /></svg>
            {segmentTimeLabel(result)}
          </span>
        )}
      </span>
      <span className="card-body">
        <span className="card-title">{label}</span>
        <span className="card-sub">{baseName(result.media_path)}</span>
        <span className="card-foot">
          <span>{result.media_kind === 'video' ? 'Vidéo' : 'Image'}</span>
          {result.media_kind === 'image' && <span>{segmentTimeLabel(result)}</span>}
        </span>
      </span>
    </button>
  );
}
