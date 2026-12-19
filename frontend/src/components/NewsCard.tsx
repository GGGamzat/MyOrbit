import { useId } from 'react';
import type { FeedbackValue, NewsItemOut } from '../api/newsTypes';
import { formatMoment } from '../lib/entertainment';
import { FEEDBACK_BUTTONS, FEEDBACK_LABELS, formatNumber, formatSigned, positionShift } from '../lib/news';

interface Props {
  item: NewsItemOut;
  busy: boolean; // идёт запрос по этой новости: кнопки отключены
  onMark: (item: NewsItemOut, value: FeedbackValue | null) => void;
}

const VALUES: FeedbackValue[] = ['interesting', 'not_interesting'];
const ICONS: Record<FeedbackValue, string> = { interesting: '👍', not_interesting: '👎' };

/** Одна новость: заголовок-ссылка, источник и дата, причины попадания, разбивка балла, отметки. */
export function NewsCard({ item, busy, onMark }: Props) {
  const titleId = useId();
  const hintId = useId();
  const whyId = useId();
  const shift = positionShift(item);

  return (
    <li>
      <article className="news-card" aria-labelledby={titleId} data-feedback={item.feedback ?? 'none'}>
        <div className="news-card__head">
          <span className="news-card__rank">
            <span className="sr-only">Место </span>№{item.rank}
          </span>
          <h3 id={titleId} className="news-card__title">
            <a href={item.url} target="_blank" rel="noopener noreferrer" aria-describedby={hintId}>
              {item.title}
            </a>
          </h3>
        </div>
        <span id={hintId} className="sr-only">
          Ссылка откроется на сайте источника в новой вкладке
        </span>

        <p className="news-card__meta">
          <span>{item.source_title}</span>
          <span aria-hidden="true"> · </span>
          <span>{item.category_title}</span>
          <span aria-hidden="true"> · </span>
          <time dateTime={item.published_at}>{formatMoment(item.published_at)}</time>
        </p>

        <div className="news-card__why">
          <p id={whyId} className="news-card__why-title">
            Почему в подборке
          </p>
          <ul className="news-reasons" aria-labelledby={whyId}>
            {item.reasons.map((reason, i) => (
              <li key={i}>{reason}</li>
            ))}
          </ul>
          {shift && <p className={`news-shift news-shift--${shift.kind}`}>{shift.text}</p>}
        </div>

        <details className="news-breakdown">
          <summary>Как посчитан балл: {formatNumber(item.score)}</summary>
          <div className="table-scroll">
            <table>
              <caption className="sr-only">Вклад факторов в балл новости</caption>
              <thead>
                <tr>
                  <th scope="col">Фактор</th>
                  <th scope="col">Вес</th>
                  <th scope="col">Значение</th>
                  <th scope="col">Вклад</th>
                </tr>
              </thead>
              <tbody>
                {item.breakdown.map((f) => (
                  <tr key={f.id}>
                    <th scope="row">{f.title}</th>
                    <td>{formatSigned(f.weight)}</td>
                    <td>{formatNumber(f.value)}</td>
                    <td>{formatSigned(f.contribution)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="muted">Балл — сумма вкладов, вклад = вес × значение. При равных баллах выше более свежая новость.</p>
        </details>

        <div className="news-card__actions">
          {VALUES.map((value) => {
            const pressed = item.feedback === value;
            return (
              <button
                key={value}
                type="button"
                className="btn btn--small news-mark"
                aria-pressed={pressed}
                aria-label={`${FEEDBACK_BUTTONS[value]}: ${item.title}`}
                data-feedback-key={`${item.id}:${value}`}
                disabled={busy}
                onClick={() => onMark(item, pressed ? null : value)}
              >
                <span aria-hidden="true">{ICONS[value]} </span>
                {FEEDBACK_BUTTONS[value]}
                {pressed && <span aria-hidden="true"> ✓</span>}
              </button>
            );
          })}
        </div>
        {item.feedback && (
          <p className="news-card__mark-state">
            Ваша отметка: {FEEDBACK_LABELS[item.feedback]}. Нажмите на неё ещё раз, чтобы снять.
          </p>
        )}
      </article>
    </li>
  );
}