import { ApiError } from '../api/client';
import { useHoroscope } from '../hooks/queries';
import { formatLongDate } from '../lib/dates';
import { HOROSCOPE_RULE, horoscopeDayNote } from '../lib/entertainment';
import { Disclaimer, FunBlock } from './FunBlock';
import { EmptyState, ErrorState, TileSkeleton } from './states';

interface Props {
  day: string;
  today: string;
}

export function HoroscopeBlock({ day, today }: Props) {
  const q = useHoroscope(day);

  let content;
  if (q.isPending) {
    content = <TileSkeleton rows={4} />;
  } else if (q.isError) {
    const error = q.error;
    if (error instanceof ApiError && error.code === 'date_out_of_range') {
      // Не сбой, а правило backend (±365 дней): повтор бессмыслен, поэтому без кнопки «Повторить»
      content = <EmptyState title="Гороскоп на этот день недоступен">{error.message}</EmptyState>;
    } else if (error instanceof ApiError && error.code === 'profile_not_found') {
      content = <EmptyState title="Нужен профиль">Гороскоп считается по знаку зодиака из профиля, а профиль ещё не создан.</EmptyState>;
    } else {
      content = <ErrorState error={error} onRetry={() => void q.refetch()} />;
    }
  } else {
    const h = q.data;
    const note = horoscopeDayNote(day, today);
    content = (
      <>
        <p className="horoscope__sign">
          <span aria-hidden="true" className="horoscope__symbol">
            {h.sign.symbol}
          </span>{' '}
          {h.sign.name} · {formatLongDate(h.date, { year: true })}
        </p>
        {note && <p className="muted">{note}</p>}
        <p className="horoscope__general">{h.general}</p>
        <dl className="horoscope__areas">
          {h.areas.map((a) => (
            <div key={a.id} className="horoscope__area">
              <dt>{a.title}</dt>
              <dd>{a.text}</dd>
            </div>
          ))}
        </dl>
        <p>
          Счастливое число: <strong>{h.lucky_number}</strong>
        </p>
        <div className="intention">
          <h4 className="intention__title">Установка дня</h4>
          <p>{h.intention}</p>
        </div>
        <p className="fun-rules">{HOROSCOPE_RULE}</p>
        <Disclaimer text={h.disclaimer} />
      </>
    );
  }

  return <FunBlock title="Гороскоп и установка дня">{content}</FunBlock>;
}