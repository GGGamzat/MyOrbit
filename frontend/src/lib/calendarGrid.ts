import { toIso } from './dates';

export interface GridCell {
  iso: string;
  day: number;
}

/**
 * Сетка месяца для таблицы «Пн–Вс»: плоский список ячеек, длина кратна 7.
 * null — пустая ячейка до первого и после последнего дня месяца.
 */
export function buildMonthGrid(year: number, month: number): (GridCell | null)[] {
  const firstWeekday = new Date(Date.UTC(year, month - 1, 1)).getUTCDay(); // 0 = воскресенье
  const offset = (firstWeekday + 6) % 7; // сдвиг для недели, которая начинается с понедельника
  const daysInMonth = new Date(Date.UTC(year, month, 0)).getUTCDate();

  const cells: (GridCell | null)[] = Array.from({ length: offset }, () => null);
  for (let day = 1; day <= daysInMonth; day += 1) {
    cells.push({ iso: toIso({ year, month, day }), day });
  }
  while (cells.length % 7 !== 0) cells.push(null);
  return cells;
}

export function chunkWeeks<T>(cells: T[]): T[][] {
  const weeks: T[][] = [];
  for (let i = 0; i < cells.length; i += 7) weeks.push(cells.slice(i, i + 7));
  return weeks;
}