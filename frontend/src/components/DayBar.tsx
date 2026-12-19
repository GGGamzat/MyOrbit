import { formatLongDate } from '../lib/dates';

interface Props {
  day: string;
  today: string;
  onSelect: (iso: string) => void;
}

/** Показывает выбранный день: именно по нему строятся привычки, а на следующих этапах гороскоп и Таро. */
export function DayBar({ day, today, onSelect }: Props) {
  const kind = day === today ? 'Сегодня' : day < today ? 'Прошедший день' : 'Будущий день';
  return (
    <div className="daybar">
      <div aria-live="polite">
        <span className="daybar__kind">{kind}</span>
        <p className="daybar__date">
          <span className="sr-only">Выбранный день: </span>
          {formatLongDate(day, { weekday: true, year: true })}
        </p>
      </div>
      {day !== today && (
        <button type="button" className="btn" onClick={() => onSelect(today)}>
          К сегодняшнему дню
        </button>
      )}
    </div>
  );
}