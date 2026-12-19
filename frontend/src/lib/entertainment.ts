import type { DiceRollItem, TarotDayOut, TarotDrawOut } from '../api/entertainmentTypes';

// Чистые функции без React: правила и тексты развлекательной плитки. Тестируются отдельно.

export type TarotState = 'ready' | 'drawn' | 'future';

/**
 * Состояние блока Таро выводится только из ответа backend:
 * карта есть → drawn; карты нет, но can_draw = true → ready; карты нет и can_draw = false → день в будущем
 * (backend считает can_draw = «карты нет и день не позже сегодняшнего»). Дату на клиенте не сравниваем.
 */
export function tarotState(day: Pick<TarotDayOut, 'card' | 'can_draw'>): TarotState {
  if (day.card) return 'drawn';
  return day.can_draw ? 'ready' : 'future';
}

/** Правила повторного получения карты, как они реализованы на backend. Показываются у кнопки. */
export const TAROT_RULES: Record<TarotState, string> = {
  ready: 'На каждый день — одна карта. Вытянутая карта сохраняется на сервере, перетянуть её нельзя.',
  drawn: 'Карта на этот день уже вытянута и сохранена: перетянуть её нельзя. Для другого дня выберите дату в календаре.',
  future: 'Карту можно вытянуть только на сегодня или на прошедший день. Для будущих дней кнопка недоступна.',
};

/** Сообщение после действия: отличает «новая карта» от «вернулась уже вытянутая» (already_drawn). */
export function tarotNotice(draw: Pick<TarotDrawOut, 'card' | 'already_drawn'>): string {
  return draw.already_drawn
    ? `Карта на этот день уже была вытянута раньше: «${draw.card.name}». Новая не выбиралась.`
    : `Вы вытянули карту «${draw.card.name}». Она сохранена на этот день, повторно вытянуть нельзя.`;
}

export const HOROSCOPE_RULE = 'Для одного знака и одной даты текст всегда один и тот же, сколько раз его ни открывай.';

/** Пометка для прошедшего и будущего дня; для сегодняшнего пометки нет. Строки ГГГГ-ММ-ДД сравниваются как текст. */
export function horoscopeDayNote(day: string, today: string): string | null {
  if (day < today) return 'Гороскоп на прошедший день считается по тем же правилам, что и на сегодня.';
  if (day > today) return 'Гороскоп на будущий день: такой же развлекательный текст, а не прогноз.';
  return null;
}

export function diceRules(limit: number): string {
  return `Каждый бросок новый и сохраняется в истории (показаны последние ${limit}). Лимита на число бросков нет. Кубик не привязан к выбранному дню.`;
}

export const diceName = (sides: number): string => `d${sides}`;

export function diceNotice(roll: Pick<DiceRollItem, 'sides' | 'result'>): string {
  return `Бросок ${diceName(roll.sides)}: выпало ${roll.result}. Результат сохранён в истории.`;
}

/** Кубик по умолчанию — шестигранник (как на backend), если сервер его разрешает; иначе первый из разрешённых. */
export function defaultSides(allowed: number[]): number | null {
  if (allowed.includes(6)) return 6;
  return allowed[0] ?? null;
}

const momentFmt = new Intl.DateTimeFormat('ru-RU', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

/** Момент времени по часам браузера: «12 дек., 10:00». */
export function formatMoment(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : momentFmt.format(d);
}