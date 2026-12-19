// Типы повторяют backend/app/schemas.py (раздел «Развлечения»). Даты — строки ГГГГ-ММ-ДД, моменты времени — ISO-строки.

export interface EntertainmentMeta {
  is_entertainment: true;
  disclaimer: string;
}

export interface HoroscopeSignOut {
  id: string;
  name: string;
  symbol: string;
}

export interface HoroscopeAreaOut {
  id: string; // work | relationships | health
  title: string;
  text: string;
}

export interface HoroscopeOut extends EntertainmentMeta {
  date: string;
  sign: HoroscopeSignOut;
  general: string;
  areas: HoroscopeAreaOut[];
  lucky_number: number;
  intention: string; // «установка дня»
}

export interface TarotCardOut {
  id: number;
  name: string;
  meaning: string;
}

export interface TarotDayOut extends EntertainmentMeta {
  date: string;
  card: TarotCardOut | null; // null, пока карта на этот день не вытянута
  drawn_at: string | null;
  can_draw: boolean; // false, если карта уже вытянута или день в будущем
}

export interface TarotDrawOut extends EntertainmentMeta {
  date: string;
  card: TarotCardOut;
  drawn_at: string;
  already_drawn: boolean; // true: вернулась ранее вытянутая карта, новая не выбиралась
}

export interface DiceRollItem {
  id: number;
  sides: number;
  result: number;
  created_at: string;
}

export interface DiceRollOut extends DiceRollItem, EntertainmentMeta {}

export interface DiceHistoryOut extends EntertainmentMeta {
  limit: number;
  allowed_sides: number[];
  rolls: DiceRollItem[]; // новые первыми
}