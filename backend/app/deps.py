import random
from datetime import date, datetime
from zoneinfo import ZoneInfo

from app.config import settings

# Один экземпляр на процесс: SystemRandom берёт случайность у ОС (os.urandom), своего состояния нет
_system_rng = random.SystemRandom()


def get_today() -> date:
    """«Сегодня» в настроенном часовом поясе. В тестах подменяется через dependency_overrides."""
    return datetime.now(ZoneInfo(settings.timezone)).date()


def get_rng() -> random.Random:
    """Источник случайности для Таро и кубика. В тестах подменяется детерминированным."""
    return _system_rng