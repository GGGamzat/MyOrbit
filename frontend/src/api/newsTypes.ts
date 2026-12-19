// Типы повторяют backend/app/schemas.py (разделы «Новости» и «Адаптация подборки»). Моменты времени — ISO-строки.

export type FeedbackValue = 'interesting' | 'not_interesting';

export interface NewsFactorOut {
  id: string; // interest | recency | diversity | feedback
  title: string;
  weight: number; // у штрафа за повтор источника отрицательный
  value: number;
  contribution: number; // вес × значение
}

export interface NewsItemOut {
  id: string; // url_hash: он же id для отметок
  title: string;
  url: string;
  source_id: string;
  source_title: string;
  category: string;
  category_title: string;
  published_at: string;
  rank: number;
  score: number;
  reasons: string[];
  breakdown: NewsFactorOut[];
  feedback: FeedbackValue | null;
  position_without_adaptation: number | null; // null: без отметок новость была бы дальше BASELINE_DEPTH
}

export interface NewsSourceOut {
  id: string;
  title: string;
  category: string;
  language: string;
  status: 'ok' | 'error';
  last_attempt_at: string | null;
  last_success_at: string | null;
  error: string | null;
}

export interface NewsProfileSnapshotOut {
  interests: string[];
  mode: 'personalized' | 'chronological';
  profile_updated_at: string;
}

export interface NewsAdaptationOut {
  applied: boolean;
  marks_total: number;
  marks_interesting: number;
  marks_not_interesting: number;
  active_weights: number;
  items_moved: number;
  summary: string;
}

export interface NewsOut {
  items: NewsItemOut[];
  sources: NewsSourceOut[];
  fetched_at: string | null;
  stale: boolean;
  profile_snapshot: NewsProfileSnapshotOut;
  adaptation: NewsAdaptationOut;
  attribution: string;
}

export interface FeedbackOut {
  id: string;
  value: FeedbackValue;
  title: string;
  url: string;
  category: string;
  category_title: string;
  source_id: string;
  source_title: string;
  marked_at: string;
}

export type RecentFeedbackOut = FeedbackOut;

export interface AdaptationWeightOut {
  id: string;
  title: string;
  weight: number; // эффективный: с затуханием и пределом; именно он участвует в подборе
  at_limit: boolean;
  interesting_count: number;
  not_interesting_count: number;
  updated_at: string;
}

export interface AdaptationRulesOut {
  category_step: number;
  source_step: number;
  category_max: number;
  source_max: number;
  half_life_days: number;
  min_effective_weight: number;
  feedback_weight: number;
  feedback_clamp: number;
  baseline_depth: number;
}

export interface AdaptationOut {
  as_of: string;
  applied: boolean;
  marks_total: number;
  marks_interesting: number;
  marks_not_interesting: number;
  categories: AdaptationWeightOut[];
  sources: AdaptationWeightOut[];
  recent_feedback: RecentFeedbackOut[];
  rules: AdaptationRulesOut;
  notes: string[];
}

export interface AdaptationResetOut {
  removed_marks: number;
  removed_weights: number;
  reset_at: string;
}