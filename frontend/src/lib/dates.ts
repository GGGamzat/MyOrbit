// Чистая логика дат. Работаем со строками ГГГГ-ММ-ДД и UTC-арифметикой, чтобы часовой пояс браузера не сдвигал день.

export const MIN_YEAR = 1900;
export const MAX_YEAR = 2100;
export const MAX_AGE = 120;

export interface YMD {
  year: number;
  month: number;
  day: number;
}

const ISO_RE = /^(\d{4})-(\d{2})-(\d{2})$/;

const pad = (n: number, width = 2) => String(n).padStart(width, '0');

export function parseIso(value: string): YMD | null {
  const m = ISO_RE.exec(value);
  if (!m) return null;
  const year = Number(m[1]);
  const month = Number(m[2]);
  const day = Number(m[3]);
  const d = new Date(Date.UTC(year, month - 1, day));
  // Round-trip отсекает несуществующие даты вроде 2026-02-30
  if (d.getUTCFullYear() !== year || d.getUTCMonth() !== month - 1 || d.getUTCDate() !== day) return null;
  return { year, month, day };
}

export function toIso({ year, month, day }: YMD): string {
  return `${pad(year, 4)}-${pad(month)}-${pad(day)}`;
}

export function isSupportedDay(value: string): boolean {
  const p = parseIso(value);
  return p !== null && p.year >= MIN_YEAR && p.year <= MAX_YEAR;
}

export function addDays(iso: string, delta: number): string {
  const p = parseIso(iso);
  if (!p) throw new Error(`Некорректная дата: ${iso}`);
  const d = new Date(Date.UTC(p.year, p.month - 1, p.day + delta));
  return toIso({ year: d.getUTCFullYear(), month: d.getUTCMonth() + 1, day: d.getUTCDate() });
}

/** Последние n дней, заканчивая endIso, по возрастанию. */
export function lastNDays(endIso: string, n: number): string[] {
  return Array.from({ length: n }, (_, i) => addDays(endIso, i - (n - 1)));
}

export interface YearMonth {
  year: number;
  month: number;
}

export function monthOf(iso: string): YearMonth {
  const p = parseIso(iso);
  if (!p) throw new Error(`Некорректная дата: ${iso}`);
  return { year: p.year, month: p.month };
}

export function addMonths({ year, month }: YearMonth, delta: number): YearMonth {
  const index = year * 12 + (month - 1) + delta;
  return { year: Math.floor(index / 12), month: (index % 12) + 1 };
}

export function isMonthSupported({ year }: YearMonth): boolean {
  return year >= MIN_YEAR && year <= MAX_YEAR;
}

export function calculateAge(birthIso: string, todayIso: string): number {
  const b = parseIso(birthIso);
  const t = parseIso(todayIso);
  if (!b || !t) throw new Error('Некорректная дата');
  let age = t.year - b.year;
  if (t.month < b.month || (t.month === b.month && t.day < b.day)) age -= 1;
  return age;
}

/** Проверка даты рождения на клиенте. Возвращает текст ошибки или null. Сервер всё равно проверит заново. */
export function validateBirthDate(value: string, today: string): string | null {
  if (!value) return 'Укажите дату рождения';
  if (!parseIso(value)) return 'Введите существующую дату в формате ГГГГ-ММ-ДД';
  if (value > today) return 'Дата рождения не может быть в будущем';
  if (calculateAge(value, today) > MAX_AGE) return `Возраст не может превышать ${MAX_AGE} лет`;
  return null;
}

const dayMonthFmt = new Intl.DateTimeFormat('ru-RU', { day: 'numeric', month: 'long', timeZone: 'UTC' });
const weekdayFmt = new Intl.DateTimeFormat('ru-RU', { weekday: 'long', timeZone: 'UTC' });
const monthFmt = new Intl.DateTimeFormat('ru-RU', { month: 'long', timeZone: 'UTC' });

/** «12 декабря», «12 декабря 2026», «суббота, 12 декабря 2026». Год собираем сами, чтобы не получить « г.». */
export function formatLongDate(iso: string, opts: { weekday?: boolean; year?: boolean } = {}): string {
  const p = parseIso(iso);
  if (!p) return iso;
  const date = new Date(Date.UTC(p.year, p.month - 1, p.day));
  let text = dayMonthFmt.format(date);
  if (opts.year) text += ` ${p.year}`;
  if (opts.weekday) text = `${weekdayFmt.format(date)}, ${text}`;
  return text;
}

export function formatMonthTitle({ year, month }: YearMonth): string {
  return `${monthFmt.format(new Date(Date.UTC(year, month - 1, 1)))} ${year}`;
}

/** pluralize(21, ['год','года','лет']) → «год» */
export function pluralize(n: number, forms: [string, string, string]): string {
  const abs = Math.abs(n) % 100;
  const last = abs % 10;
  if (abs > 10 && abs < 20) return forms[2];
  if (last > 1 && last < 5) return forms[1];
  if (last === 1) return forms[0];
  return forms[2];
}