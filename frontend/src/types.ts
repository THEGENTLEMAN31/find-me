export type MediaKind = 'image' | 'video';
export type Space = 'object' | 'frame' | 'all';

export interface Segment {
  seg_id: number;
  media_id: number;
  media_path: string;
  media_kind: MediaKind;
  kind: 'object' | 'frame';
  label: string;
  score: number;
  space_score: number;
  space: 'object' | 'frame';
  t_start: number | null;
  t_end: number | null;
  t_best: number | null;
  crop: string;
  box: number[];
  det_score: number;
  frame_seg_id: number | null;
  duration: number | null;
  width: number | null;
  height: number | null;
  det_t_best?: number | null;
}

export interface LabelFacet {
  id: string;
  count: number;
}

export interface Stats {
  media: number;
  images: number;
  videos: number;
  segments: number;
  objects: number;
  frames: number;
  vectors: number;
  spaces: Record<string, number>;
  crops: number;
  size_mb: number;
  labels: LabelFacet[];
  model: string;
}

export interface SearchFilters {
  media: 'all' | 'image' | 'video';
  space: Space;
  label: string;
  sort: 'relevance' | 'recent' | 'name';
  top: number;
}

export interface SearchCriteria extends SearchFilters {
  q: string;
}

export interface Confidence {
  level: 'normal' | 'low' | 'none';
  top_score: number | null;
  threshold: number;
}

export interface SearchResponse {
  query: string;
  expansions: string[];
  confidence: Confidence;
  total: number;
  count: number;
  ms: number;
  timings: { embed: number; search: number };
  filters: SearchFilters;
  results: Segment[];
}

export interface BoxInfo {
  seg_id: number;
  label: string;
  score: number;
  box: number[];
  selected: boolean;
  t_best: number | null;
}

export interface FrameInfo {
  seg_id: number;
  t_start: number | null;
  t_end: number | null;
  t_best: number | null;
}

export interface FrameResponse {
  segment: {
    seg_id: number;
    media_id: number;
    kind: string;
    label: string;
    t_start: number | null;
    t_end: number | null;
    det_score: number;
    box: number[];
    t_best: number | null;
    frame_seg_id: number | null;
  };
  frame: FrameInfo | null;
  width: number;
  height: number;
  media_kind: MediaKind;
  media_path: string;
  boxes: BoxInfo[];
}
