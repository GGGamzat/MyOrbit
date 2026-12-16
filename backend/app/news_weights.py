from dataclasses import dataclass
from typing import Final


@dataclass(frozen=True, slots=True)
class RankingParams:
    """Все числа подбора в одном месте. Балл = сумма (вес × значение) по факторам."""

    interest_weight: float = 1.0          # значение 1, если категория есть в интересах, иначе 0
    recency_weight: float = 0.6           # значение 0.5^(возраст / период полураспада), от 0 до 1
    recency_half_life_hours: float = 12.0
    diversity_penalty: float = 0.1        # штраф за каждый повтор источника выше в подборке
    diversity_max_repeats: int = 6        # после стольких повторов штраф перестаёт расти
    feedback_weight: float = 1.0          # задел на этап 5: сумма поправок по категории и источнику
    feedback_clamp: float = 1.0           # значение поправки ограничено диапазоном [-clamp, +clamp]


DEFAULT_PARAMS: Final[RankingParams] = RankingParams()

FACTOR_ORDER: Final[tuple[str, ...]] = ("interest", "recency", "diversity", "feedback")

FACTOR_TITLES: Final[dict[str, str]] = {
    "interest": "Совпадение с интересами",
    "recency": "Свежесть",
    "diversity": "Разнообразие источников",
    "feedback": "Ваши отметки",
}