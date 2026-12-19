import { request } from './client';
import type {
  DiceHistoryOut,
  DiceRollOut,
  HoroscopeOut,
  TarotDayOut,
  TarotDrawOut,
} from './entertainmentTypes';
import type { AdaptationOut, AdaptationResetOut, FeedbackOut, FeedbackValue, NewsOut } from './newsTypes';
import type {
  CalendarOut,
  CheckOut,
  DayOut,
  HabitCreate,
  HabitOut,
  HabitPatch,
  HistoryOut,
  InterestOut,
  ProfileIn,
  ProfileOut,
  TodayOut,
} from './types';

export const api = {
  getToday: (signal?: AbortSignal) => request<TodayOut>('GET', '/api/today', undefined, signal),
  getInterests: (signal?: AbortSignal) => request<InterestOut[]>('GET', '/api/interests', undefined, signal),

  getProfile: (signal?: AbortSignal) => request<ProfileOut>('GET', '/api/profile', undefined, signal),
  saveProfile: (payload: ProfileIn) => request<ProfileOut>('PUT', '/api/profile', payload),

  getCalendar: (year: number, month: number, signal?: AbortSignal) =>
    request<CalendarOut>('GET', `/api/calendar/${year}/${month}`, undefined, signal),

  getHabits: (signal?: AbortSignal) => request<HabitOut[]>('GET', '/api/habits', undefined, signal),
  createHabit: (payload: HabitCreate) => request<HabitOut>('POST', '/api/habits', payload),
  updateHabit: (id: number, patch: HabitPatch) => request<HabitOut>('PATCH', `/api/habits/${id}`, patch),
  archiveHabit: (id: number) => request<void>('DELETE', `/api/habits/${id}`),
  getDay: (day: string, signal?: AbortSignal) => request<DayOut>('GET', `/api/habits/day/${day}`, undefined, signal),
  setCheck: (id: number, day: string, done: boolean) =>
    request<CheckOut>('PUT', `/api/habits/${id}/checks/${day}`, { done }),
  getHistory: (id: number, from: string, to: string, signal?: AbortSignal) =>
    request<HistoryOut>('GET', `/api/habits/${id}/history?from=${from}&to=${to}`, undefined, signal),

  // ---------- Развлечения ----------
  getHoroscope: (day: string, signal?: AbortSignal) =>
    request<HoroscopeOut>('GET', `/api/horoscope/${day}`, undefined, signal),
  getTarot: (day: string, signal?: AbortSignal) => request<TarotDayOut>('GET', `/api/tarot/${day}`, undefined, signal),
  drawTarot: (day: string) => request<TarotDrawOut>('POST', `/api/tarot/${day}/draw`),
  getDice: (signal?: AbortSignal) => request<DiceHistoryOut>('GET', '/api/dice', undefined, signal),
  rollDice: (sides: number) => request<DiceRollOut>('POST', '/api/dice/roll', { sides }),

  // ---------- Новости и адаптация ----------
  getNews: (limit: number, signal?: AbortSignal) =>
    request<NewsOut>('GET', `/api/news?limit=${limit}`, undefined, signal),
  refreshNews: (limit: number) => request<NewsOut>('POST', `/api/news/refresh?limit=${limit}`),
  putFeedback: (id: string, value: FeedbackValue) =>
    request<FeedbackOut>('PUT', `/api/news/${id}/feedback`, { value }),
  deleteFeedback: (id: string) => request<void>('DELETE', `/api/news/${id}/feedback`),
  getAdaptation: (signal?: AbortSignal) =>
    request<AdaptationOut>('GET', '/api/news/adaptation', undefined, signal),
  resetAdaptation: () => request<AdaptationResetOut>('DELETE', '/api/news/adaptation'),
};