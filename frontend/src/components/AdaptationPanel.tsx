import { useEffect, useId, useRef, useState } from 'react';
import { describeError } from '../api/client';
import type { AdaptationOut, AdaptationWeightOut } from '../api/newsTypes';
import { useAdaptation, useResetAdaptation } from '../hooks/queries';
import { useToast } from '../hooks/toast';
import { formatMoment } from '../lib/entertainment';
import { FEEDBACK_LABELS, formatPlain, formatSigned, resetNotice, ruleSentences, weightBar } from '../lib/news';
import { ErrorState, TileSkeleton } from './states';

function WeightList({ title, rows, limit }: { title: string; rows: AdaptationWeightOut[]; limit: number }) {
  const id = useId();
  return (
    <div>
      <h4 id={id} className="subheading">
        {title} <span className="muted">(предел ±{formatPlain(limit)})</span>
      </h4>
      {rows.length === 0 ? (
        <p className="muted">Поправок нет.</p>
      ) : (
        <ul className="wlist" aria-labelledby={id}>
          {rows.map((row) => {
            const bar = weightBar(row.weight, limit);
            return (
              <li key={row.id} className="wrow">
                <span className="wrow__title">{row.title}</span>
                <span className="wrow__value">
                  {formatSigned(row.weight)}
                  {row.at_limit && <span className="badge">предел</span>}
                </span>
                <span className="wbar" aria-hidden="true">
                  {bar.side !== 'none' && (
                    <span className={`wbar__fill wbar__fill--${bar.side}`} style={{ width: `${bar.percent / 2}%` }} />
                  )}
                </span>
                <span className="wrow__counts">
                  <span aria-hidden="true">
                    👍 {row.interesting_count} · 👎 {row.not_interesting_count}
                  </span>
                  <span className="sr-only">
                    интересно: {row.interesting_count}, не интересно: {row.not_interesting_count}
                  </span>
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

interface ContentProps {
  data: AdaptationOut;
  confirming: boolean;
  resetPending: boolean;
  resetRef: React.RefObject<HTMLButtonElement>;
  cancelRef: React.RefObject<HTMLButtonElement>;
  onAskReset: () => void;
  onCancel: () => void;
  onConfirm: () => void;
}

function AdaptationContent({ data, confirming, resetPending, resetRef, cancelRef, onAskReset, onCancel, onConfirm }: ContentProps) {
  const confirmId = useId();
  const nothing = data.marks_total === 0 && data.categories.length === 0 && data.sources.length === 0;

  return (
    <>
      <p className="news-adaptation__status">
        {data.applied ? 'Адаптация сейчас влияет на порядок новостей.' : 'Адаптация сейчас не влияет на порядок новостей.'}
      </p>
      <dl className="news-counts">
        <div>
          <dt>Отметок всего</dt>
          <dd>{data.marks_total}</dd>
        </div>
        <div>
          <dt>Интересно</dt>
          <dd>{data.marks_interesting}</dd>
        </div>
        <div>
          <dt>Не интересно</dt>
          <dd>{data.marks_not_interesting}</dd>
        </div>
      </dl>

      {nothing ? (
        <p className="muted">
          Начальное состояние: отметок нет, все поправки равны 0. Отметьте новость «интересно» или «не интересно»: здесь появятся
          веса её категории и источника.
        </p>
      ) : (
        <>
          <WeightList title="Категории" rows={data.categories} limit={data.rules.category_max} />
          <WeightList title="Источники" rows={data.sources} limit={data.rules.source_max} />
        </>
      )}

      <div>
        <h4 className="subheading">Последние отметки</h4>
        {data.recent_feedback.length === 0 ? (
          <p className="muted">Отметок пока нет.</p>
        ) : (
          <ul className="news-recent">
            {data.recent_feedback.map((f) => (
              <li key={f.id}>
                <span aria-hidden="true">{f.value === 'interesting' ? '👍' : '👎'} </span>
                <strong>{FEEDBACK_LABELS[f.value]}</strong>: {f.title}
                <span className="muted">
                  {' '}
                  — {f.source_title} · {f.category_title}, {formatMoment(f.marked_at)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div>
        <h4 className="subheading">Как меняются веса</h4>
        <ul className="news-rules">
          {ruleSentences(data.rules).map((sentence, i) => (
            <li key={`rule-${i}`}>{sentence}</li>
          ))}
          <li>
            Начальное значение всех поправок — 0. «Сбросить адаптацию» удаляет все отметки и веса и возвращает именно это состояние.
          </li>
          {data.notes.map((note, i) => (
            <li key={`note-${i}`}>{note}</li>
          ))}
        </ul>
      </div>

      {confirming ? (
        <div className="state state--warn news-confirm" role="group" aria-labelledby={confirmId}>
          <p id={confirmId} className="state__title">
            Сбросить адаптацию?
          </p>
          <p className="state__text">
            Будут удалены все отметки ({data.marks_total}) и накопленные веса. Профиль и интересы не изменятся, новости останутся:
            подборка вернётся к порядку без отметок.
          </p>
          <div className="form__actions">
            <button type="button" className="btn btn--danger" onClick={onConfirm} disabled={resetPending}>
              {resetPending ? 'Сбрасываем…' : 'Да, сбросить'}
            </button>
            <button ref={cancelRef} type="button" className="btn" onClick={onCancel} disabled={resetPending}>
              Отмена
            </button>
          </div>
        </div>
      ) : (
        <div>
          <button ref={resetRef} type="button" className="btn btn--small" disabled={nothing} onClick={onAskReset}>
            Сбросить адаптацию
          </button>
          {nothing && <p className="muted news-reset-hint">Сбрасывать нечего: отметок нет.</p>}
        </div>
      )}
    </>
  );
}

/**
 * Параметры адаптации: текущие веса, счётчики, последние отметки, правила и сброс с подтверждением.
 * Свои запрос и состояния: ошибка здесь не мешает списку новостей, а ошибка новостей не мешает этому блоку.
 */
export function AdaptationPanel({ onNotice }: { onNotice: (text: string) => void }) {
  const q = useAdaptation();
  const reset = useResetAdaptation();
  const toast = useToast();
  const headingId = useId();
  const [confirming, setConfirming] = useState(false);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const resetRef = useRef<HTMLButtonElement>(null);
  const cancelRef = useRef<HTMLButtonElement>(null);
  const wasConfirming = useRef(false);

  // Фокус не теряется: при открытии подтверждения он на «Отмене» (безопасный вариант),
  // при закрытии возвращается на кнопку сброса, а если она стала неактивной, на заголовок блока
  useEffect(() => {
    if (confirming) {
      wasConfirming.current = true;
      cancelRef.current?.focus();
    } else if (wasConfirming.current) {
      wasConfirming.current = false;
      const button = resetRef.current;
      (button && !button.disabled ? button : headingRef.current)?.focus();
    }
  }, [confirming]);

  const doReset = () =>
    reset.mutate(undefined, {
      onSuccess: (result) => {
        setConfirming(false);
        onNotice(resetNotice(result.removed_marks, result.removed_weights));
      },
      onError: (error) => toast.error(`Не удалось сбросить адаптацию: ${describeError(error)}`),
    });

  let body;
  if (q.isPending) {
    body = <TileSkeleton rows={4} />;
  } else if (q.isError) {
    body = <ErrorState error={q.error} title="Не удалось загрузить параметры адаптации" onRetry={() => void q.refetch()} />;
  } else {
    body = (
      <AdaptationContent
        data={q.data}
        confirming={confirming}
        resetPending={reset.isPending}
        resetRef={resetRef}
        cancelRef={cancelRef}
        onAskReset={() => setConfirming(true)}
        onCancel={() => setConfirming(false)}
        onConfirm={doReset}
      />
    );
  }

  return (
    <section className="news-adaptation" aria-labelledby={headingId}>
      <h3 id={headingId} ref={headingRef} tabIndex={-1} className="news-adaptation__title">
        Адаптация подборки
      </h3>
      {body}
    </section>
  );
}