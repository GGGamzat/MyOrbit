import { useEffect, useState } from 'react';
import type { CalendarDayOut } from '../api/types';
import { useCalendar } from '../hooks/queries';
import { buildMonthGrid, chunkWeeks } from '../lib/calendarGrid';
import { addMonths, formatLongDate, formatMonthTitle, isMonthSupported, monthOf } from '../lib/dates';
import { ErrorState, TileSkeleton } from './states';
import { Tile } from './Tile';

const WEEKDAYS: { short: string; full: string }[] = [
  { short: 'Пн', full: 'понедельник' },
  { short: 'Вт', full: 'вторник' },
  { short: 'Ср', full: 'среда' },
  { short: 'Чт', full: 'четверг' },
  { short: 'Пт', full: 'пятница' },
  { short: 'Сб', full: 'суббота' },
  { short: 'Вс', full: 'воскресенье' },
];

function cellLabel(d: CalendarDayOut): string {
  const parts = [formatLongDate(d.date, { year: true })];
  if (d.is_today) parts.push('сегодня');
  if (d.is_birthday) parts.push('день рождения');
  if (d.is_future) parts.push('будущий день');
  else if (d.habits_total > 0) parts.push(`выполнено ${d.habits_done} из ${d.habits_total}`);
  return parts.join(', ');
}

interface Props {
  selectedDay: string;
  onSelect: (iso: string) => void;
}

export function CalendarTile({ selectedDay, onSelect }: Props) {
  const [view, setView] = useState(() => monthOf(selectedDay));
  // Выбранный день изменился снаружи (кнопка «К сегодняшнему дню», «Назад»): показываем его месяц
  useEffect(() => setView(monthOf(selectedDay)), [selectedDay]);

  const q = useCalendar(view.year, view.month);
  const prev = addMonths(view, -1);
  const next = addMonths(view, 1);

  const nav = (
    <div className="cal-nav">
      <button type="button" className="btn btn--icon" aria-label="Предыдущий месяц" disabled={!isMonthSupported(prev)} onClick={() => setView(prev)}>
        ‹
      </button>
      <button type="button" className="btn btn--icon" aria-label="Следующий месяц" disabled={!isMonthSupported(next)} onClick={() => setView(next)}>
        ›
      </button>
    </div>
  );

  let body;
  if (q.isPending) {
    body = <TileSkeleton rows={6} />;
  } else if (q.isError) {
    body = <ErrorState error={q.error} onRetry={() => void q.refetch()} />;
  } else {
    const byDate = new Map(q.data.days.map((d) => [d.date, d]));
    const weeks = chunkWeeks(buildMonthGrid(q.data.year, q.data.month));
    body = (
      <div aria-busy={q.isPlaceholderData}>
        <table className="cal">
          <caption className="cal__caption" aria-live="polite">
            {formatMonthTitle(view)}
          </caption>
          <thead>
            <tr>
              {WEEKDAYS.map((w) => (
                <th key={w.short} scope="col" abbr={w.full}>
                  {w.short}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {weeks.map((week, wi) => (
              <tr key={wi}>
                {week.map((cell, ci) => {
                  if (!cell) return <td key={ci} className="cal__empty" />;
                  const d = byDate.get(cell.iso);
                  if (!d) return <td key={ci} />;
                  const selected = d.date === selectedDay;
                  const classes = ['cal__day'];
                  if (selected) classes.push('is-selected');
                  if (d.is_today) classes.push('is-today');
                  if (d.is_future) classes.push('is-future');
                  return (
                    <td key={ci}>
                      <button
                        type="button"
                        className={classes.join(' ')}
                        aria-pressed={selected}
                        aria-current={d.is_today ? 'date' : undefined}
                        aria-label={cellLabel(d)}
                        onClick={() => onSelect(d.date)}
                      >
                        <span aria-hidden="true" className="cal__num">
                          {d.day}
                        </span>
                        {d.is_birthday && (
                          <span aria-hidden="true" className="cal__bday">
                            🎂
                          </span>
                        )}
                        {d.percent !== null && (
                          <span aria-hidden="true" className="cal__bar">
                            <span style={{ width: `${d.percent}%` }} />
                          </span>
                        )}
                      </button>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
        <ul className="legend" aria-label="Обозначения">
          <li>
            <span className="legend__dot legend__dot--today" aria-hidden="true" /> сегодня
          </li>
          <li>
            <span aria-hidden="true">🎂</span> день рождения
          </li>
          <li>
            <span className="legend__bar" aria-hidden="true" /> доля выполненных привычек
          </li>
        </ul>
      </div>
    );
  }

  return (
    <Tile accent="calendar" icon="📅" title="Календарь" actions={nav}>
      {body}
    </Tile>
  );
}