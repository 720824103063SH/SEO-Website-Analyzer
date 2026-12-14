from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    mongodb_uri: str | None = None
    mongodb_database: str | None = None
    frontend_origin: str | None = None
    google_client_id: str | None = None
    google_client_secret: str | None = None
    google_redirect_uri: str | None = None
    session_secret: str | None = None
    token_encryption_key: str | None = None
    pagespeed_api_key: str | None = None
    max_crawl_pages: int = 15
    crawl_timeout_seconds: float = 12.0

    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
