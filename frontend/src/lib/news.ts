import type { AdaptationRulesOut, FeedbackValue, NewsItemOut, NewsOut, NewsSourceOut } from '../api/newsTypes';
import { pluralize } from './dates';

// Чистые функции плитки «Новости»: форматирование чисел, сравнение подборок «до / после»,
// тексты объяснений. Без React и сети, тестируются отдельно (news.test.ts).

/** Сколько новостей просим у backend (по умолчанию он отдаёт 20, максимум 50). */
export const NEWS_LIMIT = 20;

export const FEEDBACK_LABELS: Record<FeedbackValue, string> = {
  interesting: 'интересно',
  not_interesting: 'не интересно',
};

export const FEEDBACK_BUTTONS: Record<FeedbackValue, string> = {
  interesting: 'Интересно',
  not_interesting: 'Не интересно',
};

const MINUS = '−';

function roundsToZero(n: number, digits: number): boolean {
  return Number(Math.abs(n).toFixed(digits)) === 0;
}

/** 1.4812 → «1,48»; −0.5 → «−0,50». Запятая как в русском тексте, минус настоящий. */
export function formatNumber(n: number, digits = 2): string {
  const text = Math.abs(n).toFixed(digits).replace('.', ',');
  return n < 0 && !roundsToZero(n, digits) ? `${MINUS}${text}` : text;
}

/** С явным знаком: «+0,15», «−0,60»; всё, что округляется до нуля, — «0». */
export function formatSigned(n: number, digits = 2): string {
  if (roundsToZero(n, digits)) return '0';
  return `${n > 0 ? '+' : MINUS}${Math.abs(n).toFixed(digits).replace('.', ',')}`;
}

/** Число из правил как есть, но с запятой: 0.15 → «0,15», 30 → «30». */
export function formatPlain(n: number): string {
  return String(n).replace('.', ',');
}

export function shorten(text: string, max = 80): string {
  return text.length <= max ? text : `${text.slice(0, max - 1).trimEnd()}…`;
}

function capitalize(text: string): string {
  return text ? text[0].toUpperCase() + text.slice(1) : text;
}

// ---------- Что изменилось в порядке ----------

export interface RankChange {
  id: string;
  title: string;
  from: number;
  to: number;
}

export interface OrderDiff {
  moved: RankChange[]; // были и до, и после, но на другом месте; самые сильные сдвиги первыми
  entered: number; // появились в подборке
  left: number; // выбыли из подборки
}

/** Сравнивает две подборки по полю rank. */
export function diffOrder(prev: readonly NewsItemOut[], next: readonly NewsItemOut[]): OrderDiff {
  const prevRank = new Map(prev.map((item) => [item.id, item.rank]));
  const nextIds = new Set(next.map((item) => item.id));
  const moved: RankChange[] = [];
  let entered = 0;
  for (const item of next) {
    const from = prevRank.get(item.id);
    if (from === undefined) entered += 1;
    else if (from !== item.rank) moved.push({ id: item.id, title: item.title, from, to: item.rank });
  }
  const left = prev.filter((item) => !nextIds.has(item.id)).length;
  moved.sort((a, b) => Math.abs(b.from - b.to) - Math.abs(a.from - a.to) || a.to - b.to);
  return { moved, entered, left };
}

/** Фраза без точки и с маленькой буквы: её вставляют в более длинное сообщение. */
export function describeOrderDiff(diff: OrderDiff): string {
  if (diff.moved.length === 0 && diff.entered === 0 && diff.left === 0) {
    return 'порядок показанных новостей не изменился';
  }
  const parts: string[] = [];
  if (diff.moved.length > 0) {
    const n = diff.moved.length;
    const top = diff.moved[0];
    parts.push(`изменилось место у ${n} ${pluralize(n, ['новости', 'новостей', 'новостей'])}`);
    parts.push(`больше всего сдвинулась «${shorten(top.title, 60)}»: №${top.from} → №${top.to}`);
  }
  if (diff.entered > 0) parts.push(`новых в подборке: ${diff.entered}`);
  if (diff.left > 0) parts.push(`выбыло из подборки: ${diff.left}`);
  return parts.join('; ');
}

/** Сообщение после отметки. value === null означает «отметку сняли». */
export function markNotice(value: FeedbackValue | null, title: string, diff: OrderDiff): string {
  const head =
    value === null
      ? `Отметка снята: «${shorten(title)}».`
      : `Отмечено «${FEEDBACK_LABELS[value]}»: «${shorten(title)}».`;
  return `${head} ${capitalize(describeOrderDiff(diff))}.`;
}

/** Сообщение после смены интересов; null, если интересы в двух ответах одинаковы. */
export function interestsNotice(prev: NewsOut, next: NewsOut, titles: ReadonlyMap<string, string>): string | null {
  const before = new Set(prev.profile_snapshot.interests);
  const after = new Set(next.profile_snapshot.interests);
  const added = [...after].filter((id) => !before.has(id));
  const removed = [...before].filter((id) => !after.has(id));
  if (added.length === 0 && removed.length === 0) return null;
  const names = (ids: string[]) => ids.map((id) => titles.get(id) ?? id).join(', ');
  const changes = [
    added.length > 0 ? `добавлено: ${names(added)}` : '',
    removed.length > 0 ? `убрано: ${names(removed)}` : '',
  ]
    .filter(Boolean)
    .join(', ');
  return `Интересы изменены, ${changes}. Подборка пересчитана: ${describeOrderDiff(diffOrder(prev.items, next.items))}.`;
}

export interface PositionShift {
  kind: 'up' | 'down';
  text: string;
}

/** Сдвиг относительно подборки без отметок; null, если место то же (или адаптации нет). */
export function positionShift(item: Pick<NewsItemOut, 'rank' | 'position_without_adaptation'>): PositionShift | null {
  const { rank, position_without_adaptation: before } = item;
  if (before === rank) return null;
  if (before === null) {
    return { kind: 'up', text: `Подняли ваши отметки: без них новость была бы далеко за пределами подборки (теперь №${rank})` };
  }
  return before > rank
    ? { kind: 'up', text: `Подняли ваши отметки: №${before} → №${rank}` }
    : { kind: 'down', text: `Опустили ваши отметки: №${before} → №${rank}` };
}

// ---------- Источники ----------

export interface SourcesState {
  total: number;
  failed: NewsSourceOut[];
  level: 'ok' | 'partial' | 'all_failed';
}

export function sourcesState(sources: readonly NewsSourceOut[]): SourcesState {
  const failed = sources.filter((s) => s.status === 'error');
  const level = failed.length === 0 ? 'ok' : failed.length === sources.length ? 'all_failed' : 'partial';
  return { total: sources.length, failed, level };
}

// ---------- Адаптация ----------

/** Полоска веса от центра: percent — доля половины полосы (0…100). Вес за пределом обрезается. */
export function weightBar(weight: number, limit: number): { side: 'pos' | 'neg' | 'none'; percent: number } {
  if (limit <= 0 || weight === 0) return { side: 'none', percent: 0 };
  return {
    side: weight > 0 ? 'pos' : 'neg',
    percent: Math.min(100, Math.round((Math.abs(weight) / limit) * 100)),
  };
}

/** Правила изменения весов человеческим языком; все числа берутся из ответа backend (rules). */
export function ruleSentences(rules: AdaptationRulesOut): string[] {
  return [
    `Отметка «интересно» увеличивает вес категории новости на ${formatPlain(rules.category_step)} и вес её источника на ${formatPlain(rules.source_step)}; «не интересно» уменьшает на столько же.`,
    `Предел веса: категория ±${formatPlain(rules.category_max)}, источник ±${formatPlain(rules.source_max)}. Упёршись в предел, вес дальше не меняется.`,
    `Вклад отметки уменьшается вдвое каждые ${formatPlain(rules.half_life_days)} дн.: старый вкус не «залипает».`,
    `Вес меньше ${formatPlain(rules.min_effective_weight)} по модулю считается нулём.`,
    `К новости применяется сумма весов её категории и источника, ограниченная ±${formatPlain(rules.feedback_clamp)}; вклад в балл = ${formatPlain(rules.feedback_weight)} × эта сумма. Новости не скрываются, а только сдвигаются выше или ниже.`,
    `Сравнение «без отметок» строится по первым ${rules.baseline_depth} новостям базовой подборки.`,
  ];
}

export function resetNotice(removedMarks: number, removedWeights: number): string {
  return `Адаптация сброшена: удалено отметок — ${removedMarks}, весов — ${removedWeights}. Подборка вернулась к порядку без отметок.`;
}