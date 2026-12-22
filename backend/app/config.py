import os
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from dotenv import dotenv_values
from pydantic import BeforeValidator, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = REPO_ROOT / ".env"

# "LLM_TEMPERATURE=" in .env means the same as leaving the line out
BlankIsNone = BeforeValidator(lambda value: None if value == "" else value)


class Settings(BaseSettings):
    """Settings from environment variables, falling back to the .env file in the repo root."""

    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8", extra="ignore")

    database_url: str
    test_database_url: str | None = None
    overpass_url: str = "https://overpass-api.de/api/interpreter"
    raw_data_dir: Path = REPO_ROOT / "data" / "raw"

    # Any OpenAI-compatible API. Without a key and a model, only the rule-based parser is used.
    llm_base_url: str = "https://openrouter.ai/api/v1"
    llm_api_key: SecretStr | None = None
    llm_model: str | None = None
    # "schema" enforces the answer format; "object" is for models that only know plain JSON mode.
    llm_json_mode: Literal["schema", "object"] = "schema"
    # Sent only when set, because not every model accepts them.
    llm_reasoning_effort: Annotated[str | None, BlankIsNone] = None
    llm_temperature: Annotated[float | None, BlankIsNone] = None


class MixedSettingsError(RuntimeError):
    pass


def refuse_mixed_settings(env_file: Path, environment: Mapping[str, str]) -> None:
    """Stop if a database or the LLM key differs between .env and the environment.

    Some terminals, such as VS Code's, turn the .env of one checkout into environment variables.
    These win over .env, so in another checkout an import would write to the first one's database.
    Preferring .env instead would ignore a variable that was set on purpose, which is as bad.
    """
    in_file = dotenv_values(env_file, encoding="utf-8")
    for name in ("DATABASE_URL", "TEST_DATABASE_URL", "LLM_API_KEY"):
        if name not in in_file or name not in environment:
            continue
        value = environment[name]
        # The tests point everything they start at the test database, and a blank key costs nothing.
        is_harmless = value.endswith("_test") if name == "DATABASE_URL" else value == ""
        if value != in_file[name] and not is_harmless:
            raise MixedSettingsError(
                f"{name} is set in the environment and differs from {env_file}. "
                "Remove the variable from this shell, or change the file."
            )


@lru_cache
def get_settings() -> Settings:
    refuse_mixed_settings(ENV_FILE, os.environ)
    return Settings()
