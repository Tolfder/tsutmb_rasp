from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql://tsutmb:change-me@localhost:5432/tsutmb_rasp"
    tz: str = "Europe/Moscow"
    data_dir: str = "data"


@lru_cache
def get_settings() -> Settings:
    return Settings()