from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Settings from environment variables, falling back to the .env file in the repo root."""

    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    database_url: str
    test_database_url: str | None = None
    overpass_url: str = "https://overpass-api.de/api/interpreter"
    raw_data_dir: Path = REPO_ROOT / "data" / "raw"


@lru_cache
def get_settings() -> Settings:
    return Settings()
