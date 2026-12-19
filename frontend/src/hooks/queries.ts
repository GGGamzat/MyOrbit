import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/endpoints';
import { ApiError } from '../api/client';
import type { DiceHistoryOut, TarotDayOut } from '../api/entertainmentTypes';
import type { FeedbackValue, NewsOut } from '../api/newsTypes';
import type { DayOut, HabitPatch, ProfileIn, ProfileOut } from '../api/types';
import { NEWS_LIMIT } from '../lib/news';

export const keys = {
  today: ['today'] as const,
  interests: ['interests'] as const,
  profile: ['profile'] as const,
  habits: ['habits'] as const, // префикс: под ним же лежат day и history, одна инвалидация обновляет всё
  habitsList: ['habits', 'list'] as const,
  day: (day: string) => ['habits', 'day', day] as const,
  history: (id: number, from: string, to: string) => ['habits', 'history', id, from, to] as const,
  calendar: (year: number, month: number) => ['calendar', year, month] as const,
  horoscopeAll: ['horoscope'] as const, // префикс: гороскоп зависит от знака из профиля
  horoscope: (day: string) => ['horoscope', day] as const,
  tarot: (day: string) => ['tarot', day] as const,
  dice: ['dice'] as const,
  newsAll: ['news'] as const, // префикс: под ним подборка и параметры адаптации
  newsList: ['news', 'list'] as const, // подборка зависит от интересов профиля
  news: (limit: number) => ['news', 'list', limit] as const,
  adaptation: ['news', 'adaptation'] as const,
};

// ---------- Чтение ----------

/** «Сегодня» по часам сервера: тот же день использует backend при проверке отметок. */
export function useToday() {
  return useQuery({
    queryKey: keys.today,
    queryFn: ({ signal }) => api.getToday(signal),
    select: (d) => d.today,
    staleTime: 60_000,
    refetchInterval: 5 * 60_000, // страница, оставленная на ночь, сама перейдёт на новый день
  });
}

export function useInterests() {
  return useQuery({
    queryKey: keys.interests,
    queryFn: ({ signal }) => api.getInterests(signal),
    staleTime: Infinity, // справочник не меняется во время работы
  });
}

/** Отсутствие профиля — штатная ситуация (онбординг), поэтому 404 превращаем в data = null, а не в ошибку. */
export function useProfile() {
  return useQuery({
    queryKey: keys.profile,
    queryFn: async ({ signal }): Promise<ProfileOut | null> => {
      try {
        return await api.getProfile(signal);
      } catch (error) {
        if (error instanceof ApiError && error.code === 'profile_not_found') return null;
        throw error;
      }
    },
  });
}

export function useHabits() {
  return useQuery({ queryKey: keys.habitsList, queryFn: ({ signal }) => api.getHabits(signal) });
}

export function useDay(day: string) {
  return useQuery({ queryKey: keys.day(day), queryFn: ({ signal }) => api.getDay(day, signal) });
}

export function useCalendar(year: number, month: number) {
  return useQuery({
    queryKey: keys.calendar(year, month),
    queryFn: ({ signal }) => api.getCalendar(year, month, signal),
    placeholderData: keepPreviousData, // при листании месяцев показываем прошлый, пока грузится новый
  });
}

export function useHistory(id: number, from: string, to: string, enabled: boolean) {
  return useQuery({
    queryKey: keys.history(id, from, to),
    queryFn: ({ signal }) => api.getHistory(id, from, to, signal),
    enabled,
  });
}

/** Ключ запроса содержит день: смена дня в календаре = другой ключ = своя загрузка (без keepPreviousData: чужой день не показываем). */
export function useHoroscope(day: string) {
  return useQuery({ queryKey: keys.horoscope(day), queryFn: ({ signal }) => api.getHoroscope(day, signal) });
}

export function useTarot(day: string) {
  return useQuery({ queryKey: keys.tarot(day), queryFn: ({ signal }) => api.getTarot(day, signal) });
}

export function useDice() {
  return useQuery({ queryKey: keys.dice, queryFn: ({ signal }) => api.getDice(signal) });
}

/**
 * Подборка новостей. От выбранного дня не зависит. retry: false: первая загрузка может ходить в сеть за лентами
 * (до 5 с на ленту), и автоповтор удвоил бы ожидание; повторить можно кнопкой «Повторить».
 */
export function useNews() {
  return useQuery({
    queryKey: keys.news(NEWS_LIMIT),
    queryFn: ({ signal }) => api.getNews(NEWS_LIMIT, signal),
    retry: false,
  });
}

export function useAdaptation() {
  return useQuery({ queryKey: keys.adaptation, queryFn: ({ signal }) => api.getAdaptation(signal) });
}

// ---------- Изменения ----------

export function useSaveProfile() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: ProfileIn) => api.saveProfile(payload),
    onSuccess: (profile) => {
      qc.setQueryData(keys.profile, profile); // плитка профиля обновляется сразу из ответа сервера
      void qc.invalidateQueries({ queryKey: ['calendar'] }); // день рождения мог переехать
      void qc.invalidateQueries({ queryKey: keys.horoscopeAll }); // знак зодиака мог смениться
      void qc.invalidateQueries({ queryKey: keys.newsList }); // интересы влияют на порядок новостей (адаптацию не трогаем)
    },
  });
}

function useRefreshHabits() {
  const qc = useQueryClient();
  return () => Promise.all([qc.invalidateQueries({ queryKey: keys.habits }), qc.invalidateQueries({ queryKey: ['calendar'] })]);
}

export function useCreateHabit() {
  const refresh = useRefreshHabits();
  return useMutation({ mutationFn: api.createHabit, onSuccess: refresh });
}

export function useUpdateHabit() {
  const refresh = useRefreshHabits();
  return useMutation({
    mutationFn: ({ id, patch }: { id: number; patch: HabitPatch }) => api.updateHabit(id, patch),
    onSuccess: refresh,
  });
}

export function useArchiveHabit() {
  const refresh = useRefreshHabits();
  return useMutation({ mutationFn: (id: number) => api.archiveHabit(id), onSuccess: refresh });
}

interface CheckVars {
  habitId: number;
  day: string;
  done: boolean;
}

/**
 * Оптимистичная отметка: галочка меняется сразу, не дожидаясь сервера.
 * onMutate запоминает прежнее состояние дня, onError возвращает его, onSettled в любом случае
 * перечитывает данные с сервера (источник правды), чтобы счётчики и календарь тоже обновились.
 */
export function useSetCheck() {
  const qc = useQueryClient();
  const refresh = useRefreshHabits();
  return useMutation({
    mutationFn: ({ habitId, day, done }: CheckVars) => api.setCheck(habitId, day, done),
    onMutate: async ({ habitId, day, done }) => {
      await qc.cancelQueries({ queryKey: keys.day(day) }); // иначе запоздавший ответ затрёт оптимистичное значение
      const previous = qc.getQueryData<DayOut>(keys.day(day));
      if (previous) {
        qc.setQueryData<DayOut>(keys.day(day), {
          ...previous,
          habits: previous.habits.map((h) => (h.id === habitId ? { ...h, done } : h)),
        });
      }
      return { previous };
    },
    onError: (_error, { day }, context) => {
      if (context?.previous) qc.setQueryData(keys.day(day), context.previous);
    },
    onSettled: () => refresh(),
  });
}

/**
 * Вытянуть карту. Оптимизма нет: результат случаен и выбирается на сервере, поэтому ждём ответ
 * и кладём его в кэш запроса GET /api/tarot/{day}. Дополнительного GET не нужно: после успеха
 * там ровно то же самое (карта есть, can_draw = false).
 */
export function useDrawTarot() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (day: string) => api.drawTarot(day),
    onSuccess: (draw) => {
      qc.setQueryData<TarotDayOut>(keys.tarot(draw.date), {
        is_entertainment: draw.is_entertainment,
        disclaimer: draw.disclaimer,
        date: draw.date,
        card: draw.card,
        drawn_at: draw.drawn_at,
        can_draw: false,
      });
    },
  });
}

/** Бросок кубика: новый бросок добавляется в начало истории в кэше, хвост обрезается до limit, как на сервере. */
export function useRollDice() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (sides: number) => api.rollDice(sides),
    onSuccess: (roll) => {
      qc.setQueryData<DiceHistoryOut>(keys.dice, (old) =>
        old && {
          ...old,
          rolls: [{ id: roll.id, sides: roll.sides, result: roll.result, created_at: roll.created_at }, ...old.rolls].slice(0, old.limit),
        },
      );
    },
  });
}

export interface FeedbackVars {
  id: string;
  value: FeedbackValue | null; // null: снять отметку
}

/**
 * Поставить, заменить или снять отметку. Оптимизма нет: порядок новостей считает backend, поэтому после успеха
 * перечитываем и подборку, и параметры адаптации. onSuccess возвращает промис инвалидации: мутация считается
 * завершённой, только когда новые данные уже в кэше. Поэтому колбэк из mutate(...) видит уже пересчитанную подборку.
 */
export function useSetFeedback() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, value }: FeedbackVars): Promise<void> => {
      if (value === null) await api.deleteFeedback(id);
      else await api.putFeedback(id, value);
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.newsAll }),
    onError: (error) => {
      // Новость уже ушла из выдачи (кэш обновился): подборка устарела, перечитываем её
      if (error instanceof ApiError && error.code === 'news_not_found') {
        void qc.invalidateQueries({ queryKey: keys.newsList });
      }
    },
  });
}

/** Принудительный опрос лент. Ответ — готовая подборка, кладём её в кэш без лишнего GET. */
export function useRefreshNews() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.refreshNews(NEWS_LIMIT),
    onSuccess: (data) => {
      qc.setQueryData<NewsOut>(keys.news(NEWS_LIMIT), data);
    },
  });
}

/** Сброс адаптации: после него подборка и параметры возвращаются к начальным (перечитываем обе). */
export function useResetAdaptation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.resetAdaptation(),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.newsAll }),
  });
}