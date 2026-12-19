import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useId, useMemo, useRef, useState } from 'react';
import { ApiError, describeError } from '../api/client';
import type { FeedbackValue, NewsItemOut, NewsOut } from '../api/newsTypes';
import { keys, useInterests, useNews, useRefreshNews, useSetFeedback } from '../hooks/queries';
import { useToast } from '../hooks/toast';
import { formatMoment } from '../lib/entertainment';
import { NEWS_LIMIT, diffOrder, interestsNotice, markNotice, sourcesState } from '../lib/news';
import { AdaptationPanel } from './AdaptationPanel';
import { NewsCard } from './NewsCard';
import { EmptyState, ErrorState, TileSkeleton } from './states';
import { Tile } from './Tile';
import './news.css';

/** Какие данные повлияли на порядок: интересы профиля, режим, отметки. Всё берётся из ответа backend. */
function Influence({ data, titles }: { data: NewsOut; titles: ReadonlyMap<string, string> }) {
  const headingId = useId();
  const { profile_snapshot: snap, adaptation: ad } = data;
  const interests = snap.interests.map((id) => titles.get(id) ?? id);
  return (
    <section className="news-influence" aria-labelledby={headingId}>
      <h3 id={headingId} className="subheading">
        Что повлияло на порядок
      </h3>
      <dl className="news-influence__list">
        <div>
          <dt>Интересы профиля</dt>
          <dd>{interests.length > 0 ? interests.join(', ') : 'не выбраны'}</dd>
        </div>
        <div>
          <dt>Режим подборки</dt>
          <dd>
            {snap.mode === 'personalized'
              ? `Персональный: интересы, свежесть, разнообразие источников${ad.applied ? ', ваши отметки' : ''}`
              : 'По свежести (хронологически)'}
          </dd>
        </div>
        <div>
          <dt>Ваши отметки</dt>
          <dd>
            {ad.marks_total === 0
              ? 'пока нет'
              : `${ad.marks_total}: интересно — ${ad.marks_interesting}, не интересно — ${ad.marks_not_interesting}; активных поправок: ${ad.active_weights}; изменилось мест: ${ad.items_moved}`}
          </dd>
        </div>
        <div>
          <dt>Профиль обновлён</dt>
          <dd>{formatMoment(snap.profile_updated_at)}</dd>
        </div>
      </dl>
      <p className="muted">{ad.summary}</p>
      <p className="muted">Возраст и знак зодиака в подборе не используются.</p>
    </section>
  );
}

/** Свежесть данных и состояние источников: частичная недоступность и устаревший кэш называются прямо. */
function SourcesNotice({ data }: { data: NewsOut }) {
  const state = sourcesState(data.sources);
  const lastSuccess = (iso: string | null) => (iso ? `последний успех: ${formatMoment(iso)}` : 'ни разу не отвечал');
  return (
    <div className="news-status">
      <p className="muted">
        {data.fetched_at ? (
          <>
            Получено: <time dateTime={data.fetched_at}>{formatMoment(data.fetched_at)}</time>
          </>
        ) : (
          'Ни одна лента ещё не ответила'
        )}
        {' · '}Источники: доступно {state.total - state.failed.length} из {state.total}
      </p>

      {data.stale && (
        <div className="state state--warn">
          <p className="state__title">Источники не отвечают</p>
          <p className="state__text">
            Показаны ранее сохранённые новости: они могут быть устаревшими. Последнее успешное получение:{' '}
            {data.fetched_at ? formatMoment(data.fetched_at) : 'ни разу'}. Нажмите «Обновить», чтобы опросить источники снова.
          </p>
        </div>
      )}
      {!data.stale && state.level === 'partial' && (
        <div className="state state--warn">
          <p className="state__title">Часть источников недоступна</p>
          <p className="state__text">
            Подборка построена по источникам, которые ответили. Новости недоступных лент в неё могут не попасть.
          </p>
        </div>
      )}
      {state.failed.length > 0 && (
        <details className="news-failed">
          <summary>Какие источники недоступны ({state.failed.length})</summary>
          <ul>
            {state.failed.map((s) => (
              <li key={s.id}>
                {s.title}: {s.error ?? 'причина неизвестна'} ({lastSuccess(s.last_success_at)})
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

interface BodyProps {
  data: NewsOut;
  titles: ReadonlyMap<string, string>;
  pendingId: string | undefined;
  onMark: (item: NewsItemOut, value: FeedbackValue | null) => void;
}

function NewsBody({ data, titles, pendingId, onMark }: BodyProps) {
  return (
    <>
      <Influence data={data} titles={titles} />
      <SourcesNotice data={data} />
      {data.profile_snapshot.mode === 'chronological' && (
        <div className="state state--info">
          <p className="state__title">Интересы не выбраны</p>
          <p className="state__text">
            Интересы не выбраны: новости идут по свежести. Откройте плитку «Профиль», нажмите «Изменить» и отметьте темы: подборка
            пересчитается.
          </p>
        </div>
      )}
      {data.items.length === 0 ? (
        <EmptyState title="Новостей пока нет">
          Свежих новостей в сохранённом кэше нет, хотя часть источников отвечает. Нажмите «Обновить» чуть позже.
        </EmptyState>
      ) : (
        <ol className="news-list" role="list" aria-label="Список новостей">
          {data.items.map((item) => (
            <NewsCard key={item.id} item={item} busy={pendingId === item.id} onMark={onMark} />
          ))}
        </ol>
      )}
      <p className="muted news-attribution">{data.attribution}</p>
    </>
  );
}

function newsErrorTitle(error: unknown): string {
  return error instanceof ApiError && error.code === 'news_unavailable'
    ? 'Источники новостей недоступны'
    : 'Не удалось загрузить новости';
}

/**
 * Плитка «Новости». Серверное состояние (подборка, адаптация) живёт в React Query; здесь только текст
 * последнего действия для aria-live и перенос фокуса. Порядок и причины считает backend: клиент их показывает
 * и сравнивает «до / после», а формулу не дублирует.
 */
export function NewsTile() {
  const newsQ = useNews();
  const interestsQ = useInterests();
  const feedback = useSetFeedback();
  const refresh = useRefreshNews();
  const toast = useToast();
  const qc = useQueryClient();

  const [notice, setNotice] = useState('');
  const [focusKey, setFocusKey] = useState<string | null>(null);
  const mainRef = useRef<HTMLElement>(null);
  const prevData = useRef<NewsOut | undefined>(undefined);

  const titles = useMemo(() => new Map((interestsQ.data ?? []).map((i) => [i.id, i.title])), [interestsQ.data]);

  // Смена интересов (профиль сохранили в соседней плитке) инвалидирует подборку. Сравниваем новый ответ
  // с предыдущим и объясняем, что изменилось. Отметки и сброс объясняют сами, из своих колбэков.
  useEffect(() => {
    const data = newsQ.data;
    if (!data) return;
    const prev = prevData.current;
    prevData.current = data;
    if (!prev) return;
    const text = interestsNotice(prev, data, titles);
    if (text) setNotice(text);
  }, [newsQ.data, titles]);

  // После отметки новость может переехать в списке, а кнопка на время запроса отключается и теряет фокус:
  // возвращаем фокус на ту же кнопку, чтобы пользователь с клавиатуры не «выпал» в начало страницы
  useEffect(() => {
    if (!focusKey) return;
    mainRef.current?.querySelector<HTMLElement>(`[data-feedback-key="${focusKey}"]`)?.focus();
    setFocusKey(null);
  }, [focusKey]);

  const onMark = (item: NewsItemOut, value: FeedbackValue | null) => {
    const before = newsQ.data?.items ?? [];
    feedback.mutate(
      { id: item.id, value },
      {
        onSuccess: () => {
          // К этому моменту подборка уже перечитана (см. useSetFeedback), берём её из кэша
          const after = qc.getQueryData<NewsOut>(keys.news(NEWS_LIMIT))?.items ?? before;
          setNotice(markNotice(value, item.title, diffOrder(before, after)));
          const pressed = value ?? item.feedback;
          if (pressed) setFocusKey(`${item.id}:${pressed}`);
        },
        onError: (error) => toast.error(`Не удалось сохранить отметку: ${describeError(error)}`),
      },
    );
  };

  const onRefresh = () =>
    refresh.mutate(undefined, {
      onSuccess: (data) =>
        setNotice(
          data.fetched_at
            ? `Новости обновлены. Последнее успешное получение: ${formatMoment(data.fetched_at)}.`
            : 'Опрос выполнен, но ни один источник не ответил: показаны сохранённые новости.',
        ),
      onError: (error) => toast.error(`Не удалось обновить новости: ${describeError(error)}`),
    });

  const refetching = newsQ.isFetching && !newsQ.isPending;
  const pendingId = feedback.isPending ? feedback.variables?.id : undefined;

  let main;
  if (newsQ.isPending) {
    main = (
      <>
        <TileSkeleton rows={5} />
        <p className="muted">Первая загрузка может занять несколько секунд: сервер опрашивает ленты источников.</p>
      </>
    );
  } else if (newsQ.isError) {
    main = <ErrorState error={newsQ.error} title={newsErrorTitle(newsQ.error)} onRetry={() => void newsQ.refetch()} />;
  } else {
    main = (
      <>
        {refetching && <p className="muted">Пересчитываем подборку…</p>}
        <NewsBody data={newsQ.data} titles={titles} pendingId={pendingId} onMark={onMark} />
      </>
    );
  }

  const actions = (
    <button
      type="button"
      className="btn btn--small"
      onClick={onRefresh}
      disabled={newsQ.isPending || refresh.isPending}
      aria-label={refresh.isPending ? undefined : 'Обновить новости'}
    >
      {refresh.isPending ? 'Обновляем…' : 'Обновить'}
    </button>
  );

  return (
    <Tile accent="news" icon="📰" title="Новости" label="Реальные новости из RSS" actions={actions}>
      {/* Живая область существует всегда: скринридер озвучивает текст, появившийся в уже существующем элементе */}
      <p role="status" aria-live="polite" aria-label="Результат действия" className="news-notice">
        {notice}
      </p>
      <div className="news-layout">
        <section ref={mainRef} className="news-main" aria-label="Подборка новостей" aria-busy={refetching}>
          {main}
        </section>
        <AdaptationPanel onNotice={setNotice} />
      </div>
    </Tile>
  );
}