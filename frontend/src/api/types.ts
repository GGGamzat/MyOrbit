// Типы повторяют backend/app/schemas.py. Даты приходят строками ГГГГ-ММ-ДД, моменты времени — ISO-строками.

export interface InterestOut {
  id: string;
  title: string;
}

export interface ProfileIn {
  birth_date: string;
  interests: string[];
}

export interface ZodiacOut {
  id: string;
  name: string;
  symbol: string;
  start: string;
  end: string;
  date_range: string;
}

export interface BirthdayOut {
  next_date: string;
  days_until: number;
  is_today: boolean;
  is_tomorrow: boolean;
}

export interface ProfileOut {
  birth_date: string;
  interests: string[];
  age: number;
  zodiac: ZodiacOut;
  birthday: BirthdayOut;
  created_at: string;
  updated_at: string;
}

export interface TodayOut {
  today: string;
  timezone: string;
}

export interface HabitCreate {
  title: string;
  emoji?: string | null;
  color?: string | null;
}

// Присылаются только изменяемые поля; emoji/color: null очищает значение
export interface HabitPatch {
  title?: string;
  emoji?: string | null;
  color?: string | null;
}

export interface CompletionOut {
  done: number;
  total: number;
  percent: number;
}

export interface HabitStatsOut {
  current_streak: number;
  best_streak: number;
  completion_30d: CompletionOut;
}

export interface HabitOut {
  id: number;
  title: string;
  emoji: string | null;
  color: string | null;
  start_date: string;
  created_at: string;
  stats: HabitStatsOut;
}

export interface CheckOut {
  habit_id: number;
  date: string;
  done: boolean;
}

export interface DayHabitOut {
  id: number;
  title: string;
  emoji: string | null;
  color: string | null;
  done: boolean;
  can_check: boolean;
}

export interface DayOut {
  date: string;
  is_today: boolean;
  is_future: boolean;
  habits: DayHabitOut[];
}

export interface HistoryOut {
  habit_id: number;
  title: string;
  archived: boolean;
  from_date: string;
  to_date: string;
  checks: string[];
  stats: HabitStatsOut;
}

export interface CalendarDayOut {
  date: string;
  day: number;
  is_today: boolean;
  is_future: boolean;
  is_birthday: boolean;
  habits_total: number;
  habits_done: number;
  percent: number | null;
}

export interface CalendarOut {
  year: number;
  month: number;
  birthday: string | null;
  days: CalendarDayOut[];
}