import { useHistory } from '../hooks/queries';
import { addDays, formatLongDate, lastNDays } from '../lib/dates';
import { ErrorState, TileSkeleton } from './states';

interface Props {
  habitId: number;
  startDate: string;
  today: string;
}

/** История за 30 дней: полоска ячеек. Статус каждой ячейки есть и в тексте для скринридера, не только в цвете. */
export function HabitHistory({ habitId, startDate, today }: Props) {
  const from = addDays(today, -29);
  const q = useHistory(habitId, from, today, true);

  if (q.isPending) return <TileSkeleton rows={1} />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => void q.refetch()} title="Не удалось загрузить историю" />;

  const done = new Set(q.data.checks);
  if (done.size === 0) {
    return <p className="muted">За последние 30 дней отметок нет. Отметьте привычку сегодня, и история начнётся.</p>;
  }

  return (
    <div className="history">
      <ul className="history__strip" aria-label="Выполнение за последние 30 дней">
        {lastNDays(today, 30).map((d) => {
          const state = d < startDate ? 'before' : done.has(d) ? 'done' : 'miss';
          const text = state === 'before' ? 'привычки ещё не было' : state === 'done' ? 'выполнено' : 'не выполнено';
          return (
            <li key={d} className={`history__cell history__cell--${state}`} title={`${formatLongDate(d)}: ${text}`}>
              <span className="sr-only">
                {formatLongDate(d)}: {text}
              </span>
            </li>
          );
        })}
      </ul>
      <p className="muted">
        Выполнено {q.data.checks.length} из 30 последних дней. Ячейки слева направо: от старых дней к сегодняшнему.
      </p>
    </div>
  );
}