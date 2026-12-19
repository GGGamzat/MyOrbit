import { useCallback, useEffect, useState } from 'react';
import { isSupportedDay } from '../lib/dates';

const PARAM = 'day';

function readDayFromUrl(): string | null {
  const value = new URLSearchParams(window.location.search).get(PARAM);
  return value && isSupportedDay(value) ? value : null;
}

/**
 * Выбранный день — центральное UI-состояние страницы. Лежит в URL (?day=ГГГГ-ММ-ДД):
 * переживает перезагрузку, работает кнопка «Назад», на день можно дать ссылку.
 * Если выбран сегодняшний день, параметр убираем: страница «следует за сегодня» и завтра откроется на новом дне.
 */
export function useSelectedDay(today: string) {
  const [chosen, setChosen] = useState<string | null>(readDayFromUrl);

  useEffect(() => {
    const onPopState = () => setChosen(readDayFromUrl());
    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  const selectDay = useCallback(
    (iso: string) => {
      const url = new URL(window.location.href);
      if (iso === today) {
        url.searchParams.delete(PARAM);
        setChosen(null);
      } else {
        url.searchParams.set(PARAM, iso);
        setChosen(iso);
      }
      window.history.pushState(null, '', url);
    },
    [today],
  );

  return { day: chosen ?? today, selectDay };
}