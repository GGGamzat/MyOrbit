from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    cors_origins: str = "http://localhost:5173"
    timezone: str = "UTC"
    # Сколько минут новости считаются свежими: пока кэш свежий, запросов к лентам нет
    news_ttl_minutes: int = Field(default=15, ge=1, le=1440)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()