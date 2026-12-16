import re
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

from app.entertainment import (
    DEFAULT_DICE_SIDES,
    DICE_DISCLAIMER,
    DICE_SIDES,
    HOROSCOPE_DISCLAIMER,
    TAROT_DISCLAIMER,
)
from app.errors import DomainValueError
from app.interests import INTEREST_IDS, MAX_INTERESTS

_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_COLOR = re.compile(r"#[0-9a-fA-F]{6}", re.ASCII)

HABIT_TITLE_MAX = 60
HABIT_EMOJI_MAX = 16


class InterestOut(BaseModel):
    id: str
    title: str


class ProfileIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    birth_date: date
    interests: list[str] = Field(default_factory=list)

    @field_validator("birth_date", mode="before")
    @classmethod
    def _parse_birth_date(cls, value):
        # Строго ГГГГ-ММ-ДД: date.fromisoformat в 3.12 принимает и «20000515», и недельные форматы
        if isinstance(value, date) and not isinstance(value, datetime):
            return value
        if isinstance(value, str) and _ISO_DATE.fullmatch(value):
            try:
                return date.fromisoformat(value)
            except ValueError:  # например, 2000-02-30
                pass
        raise DomainValueError(
            "invalid_birth_date_format",
            "Дата рождения должна быть в формате ГГГГ-ММ-ДД и существовать в календаре",
            "birth_date",
        )

    @field_validator("interests")
    @classmethod
    def _check_interests(cls, value: list[str]) -> list[str]:
        if len(value) > MAX_INTERESTS:
            raise DomainValueError(
                "too_many_interests", f"Можно выбрать не больше {MAX_INTERESTS} интересов", "interests"
            )
        unknown = [i for i in value if i not in INTEREST_IDS]
        if unknown:
            raise DomainValueError("unknown_interest", f"Неизвестный интерес: {unknown[0]}", "interests")
        if len(set(value)) != len(value):
            raise DomainValueError("duplicate_interests", "Интересы не должны повторяться", "interests")
        return value


class ZodiacOut(BaseModel):
    id: str
    name: str
    symbol: str
    start: str       # "MM-DD"
    end: str         # "MM-DD"
    date_range: str  # "21 марта — 19 апреля"


class BirthdayOut(BaseModel):
    next_date: date
    days_until: int
    is_today: bool
    is_tomorrow: bool


class ProfileOut(BaseModel):
    birth_date: date
    interests: list[str]
    age: int
    zodiac: ZodiacOut
    birthday: BirthdayOut
    created_at: datetime
    updated_at: datetime


# ---------- Привычки ----------


def _normalize_title(value):
    if not isinstance(value, str):
        raise DomainValueError("invalid_title", "Название должно быть строкой", "title")
    title = " ".join(value.split())  # trim и схлопывание повторных пробелов
    if not 1 <= len(title) <= HABIT_TITLE_MAX:
        raise DomainValueError(
            "invalid_title", f"Название привычки: от 1 до {HABIT_TITLE_MAX} символов", "title"
        )
    return title


def _check_emoji(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    if len(value) > HABIT_EMOJI_MAX:
        raise DomainValueError("invalid_emoji", f"Эмодзи: не больше {HABIT_EMOJI_MAX} символов", "emoji")
    return value


def _check_color(value: str | None) -> str | None:
    if value is None:
        return None
    if not _COLOR.fullmatch(value):
        raise DomainValueError("invalid_color", "Цвет должен быть в формате #rrggbb", "color")
    return value.lower()


class HabitCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    emoji: str | None = None
    color: str | None = None

    @field_validator("title", mode="before")
    @classmethod
    def _title(cls, value):
        return _normalize_title(value)

    @field_validator("emoji")
    @classmethod
    def _emoji(cls, value):
        return _check_emoji(value)

    @field_validator("color")
    @classmethod
    def _color(cls, value):
        return _check_color(value)


class HabitPatch(BaseModel):
    """Частичное обновление: меняются только поля, реально присланные в теле (model_fields_set)."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = None
    emoji: str | None = None  # явный null очищает поле
    color: str | None = None

    @field_validator("title", mode="before")
    @classmethod
    def _title(cls, value):
        return _normalize_title(value)  # null для названия недопустим

    @field_validator("emoji")
    @classmethod
    def _emoji(cls, value):
        return _check_emoji(value)

    @field_validator("color")
    @classmethod
    def _color(cls, value):
        return _check_color(value)


class CheckIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    done: StrictBool  # строго true/false, без "yes" и 1


class CompletionOut(BaseModel):
    done: int
    total: int
    percent: int


class HabitStatsOut(BaseModel):
    current_streak: int
    best_streak: int
    completion_30d: CompletionOut


class HabitOut(BaseModel):
    id: int
    title: str
    emoji: str | None
    color: str | None
    start_date: date
    created_at: datetime
    stats: HabitStatsOut


class CheckOut(BaseModel):
    habit_id: int
    date: date
    done: bool


class DayHabitOut(BaseModel):
    id: int
    title: str
    emoji: str | None
    color: str | None
    done: bool
    can_check: bool  # false для будущих дней


class DayOut(BaseModel):
    date: date
    is_today: bool
    is_future: bool
    habits: list[DayHabitOut]


class HistoryOut(BaseModel):
    habit_id: int
    title: str
    archived: bool
    from_date: date
    to_date: date
    checks: list[date]  # выполненные дни в диапазоне, по возрастанию
    stats: HabitStatsOut  # по всей истории привычки на «сегодня», а не только по диапазону


# ---------- Календарь ----------


class CalendarDayOut(BaseModel):
    date: date
    day: int
    is_today: bool
    is_future: bool
    is_birthday: bool
    habits_total: int         # активные привычки, существовавшие в этот день
    habits_done: int
    percent: int | None       # null для будущих дней и дней без привычек


class CalendarOut(BaseModel):
    year: int
    month: int
    birthday: date | None     # дата дня рождения, если она попадает в этот месяц
    days: list[CalendarDayOut]


# ---------- Развлечения: гороскоп, Таро, кубик ----------


class EntertainmentOut(BaseModel):
    """Базовый класс ответов развлекательных функций: явная пометка и текст-предупреждение."""

    is_entertainment: Literal[True] = True
    disclaimer: str


class HoroscopeSignOut(BaseModel):
    id: str
    name: str
    symbol: str


class HoroscopeAreaOut(BaseModel):
    id: str     # work | relationships | health
    title: str
    text: str


class HoroscopeOut(EntertainmentOut):
    disclaimer: str = HOROSCOPE_DISCLAIMER
    date: date
    sign: HoroscopeSignOut
    general: str
    areas: list[HoroscopeAreaOut]
    lucky_number: int  # 1..9
    intention: str     # «установка дня»


class TarotCardOut(BaseModel):
    id: int
    name: str
    meaning: str


class TarotDayOut(EntertainmentOut):
    disclaimer: str = TAROT_DISCLAIMER
    date: date
    card: TarotCardOut | None  # null, пока карта на этот день не вытянута
    drawn_at: datetime | None
    can_draw: bool             # false, если карта уже вытянута или день в будущем


class TarotDrawOut(EntertainmentOut):
    disclaimer: str = TAROT_DISCLAIMER
    date: date
    card: TarotCardOut
    drawn_at: datetime
    already_drawn: bool        # true: вернулась ранее вытянутая карта, новая не выбиралась


class DiceRollIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sides: int = DEFAULT_DICE_SIDES

    @field_validator("sides", mode="before")
    @classmethod
    def _check_sides(cls, value):
        # bool является подклассом int, поэтому true без явной проверки превратился бы в 1
        if isinstance(value, bool) or not isinstance(value, int) or value not in DICE_SIDES:
            allowed = ", ".join(str(s) for s in DICE_SIDES)
            raise DomainValueError("invalid_sides", f"Число граней должно быть одним из: {allowed}", "sides")
        return value


class DiceRollItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sides: int
    result: int
    created_at: datetime


class DiceRollOut(DiceRollItem, EntertainmentOut):
    disclaimer: str = DICE_DISCLAIMER


class DiceHistoryOut(EntertainmentOut):
    disclaimer: str = DICE_DISCLAIMER
    limit: int
    allowed_sides: list[int]
    rolls: list[DiceRollItem]  # новые первыми


# ---------- Новости ----------

FeedbackValue = Literal["interesting", "not_interesting"]


class NewsFactorOut(BaseModel):
    id: str            # interest | recency | diversity | feedback
    title: str
    weight: float      # вес фактора (у штрафа отрицательный)
    value: float       # значение фактора для этой новости
    contribution: float  # вклад в балл = вес × значение


class NewsItemOut(BaseModel):
    id: str            # url_hash: стабильный идентификатор новости, он же id для отметок
    title: str
    url: str
    source_id: str
    source_title: str
    category: str
    category_title: str
    published_at: datetime
    rank: int
    score: float
    reasons: list[str]
    breakdown: list[NewsFactorOut]
    feedback: FeedbackValue | None                 # отметка пользователя на эту новость
    position_without_adaptation: int | None        # место в подборке без отметок; null: дальше BASELINE_DEPTH


class NewsSourceOut(BaseModel):
    id: str
    title: str
    category: str
    language: str
    status: Literal["ok", "error"]
    last_attempt_at: datetime | None
    last_success_at: datetime | None
    error: str | None


class NewsProfileSnapshotOut(BaseModel):
    """Какие данные профиля использованы при подборе."""

    interests: list[str]
    mode: Literal["personalized", "chronological"]
    profile_updated_at: datetime


class NewsAdaptationOut(BaseModel):
    """Какие отметки повлияли на этот ответ."""

    applied: bool            # true: хотя бы одна ненулевая поправка участвовала в подборе
    marks_total: int
    marks_interesting: int
    marks_not_interesting: int
    active_weights: int      # число ненулевых поправок категорий и источников
    items_moved: int         # сколько показанных новостей стоят не там, где стояли бы без адаптации
    summary: str


class NewsOut(BaseModel):
    items: list[NewsItemOut]
    sources: list[NewsSourceOut]
    fetched_at: datetime | None  # последний успешный опрос любой ленты; null, если успехов не было
    stale: bool                  # true: ни одна лента не ответила в последней попытке, показан кэш
    profile_snapshot: NewsProfileSnapshotOut
    adaptation: NewsAdaptationOut
    attribution: str


class RankingFactorInfoOut(BaseModel):
    id: str
    title: str
    weight: float
    description: str
    formula: str


class RankingInfoOut(BaseModel):
    factors: list[RankingFactorInfoOut]
    parameters: dict[str, float | int]
    tie_break: list[str]
    notes: list[str]


# ---------- Адаптация подборки ----------


class FeedbackIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: FeedbackValue


class FeedbackOut(BaseModel):
    id: str
    value: FeedbackValue
    title: str
    url: str
    category: str
    category_title: str
    source_id: str
    source_title: str
    marked_at: datetime


class RecentFeedbackOut(FeedbackOut):
    pass


class AdaptationWeightOut(BaseModel):
    id: str
    title: str
    weight: float            # эффективный: с затуханием и пределом; именно он участвует в подборе
    at_limit: bool           # упёрт в предел: новые отметки в ту же сторону уже ничего не добавят
    interesting_count: int   # действующие отметки
    not_interesting_count: int
    updated_at: datetime     # когда вес менялся в последний раз (от этого момента считается затухание)


class AdaptationRulesOut(BaseModel):
    category_step: float
    source_step: float
    category_max: float
    source_max: float
    half_life_days: float
    min_effective_weight: float
    feedback_weight: float
    feedback_clamp: float
    baseline_depth: int


class AdaptationOut(BaseModel):
    as_of: datetime
    applied: bool
    marks_total: int
    marks_interesting: int
    marks_not_interesting: int
    categories: list[AdaptationWeightOut]
    sources: list[AdaptationWeightOut]
    recent_feedback: list[RecentFeedbackOut]
    rules: AdaptationRulesOut
    notes: list[str]


class AdaptationResetOut(BaseModel):
    removed_marks: int
    removed_weights: int
    reset_at: datetime