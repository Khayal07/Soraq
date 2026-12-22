"""The .env of a checkout and inherited environment variables must never be mixed up."""

from pathlib import Path

import pytest

from app.config import MixedSettingsError, refuse_mixed_settings

MAIN = "postgresql+psycopg://soraq:secret@127.0.0.1:5434/soraq"
CLONE = "postgresql+psycopg://soraq:secret@127.0.0.1:5444/soraq"


@pytest.fixture
def env_file(tmp_path: Path) -> Path:
    path = tmp_path / ".env"
    path.write_text(
        f"DATABASE_URL={CLONE}\nTEST_DATABASE_URL={CLONE}_test\nLLM_API_KEY=\n", encoding="utf-8"
    )
    return path


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("DATABASE_URL", MAIN),
        ("TEST_DATABASE_URL", f"{MAIN}_test"),
        ("LLM_API_KEY", "sk-inherited"),
    ],
)
def test_an_inherited_value_that_differs_is_refused(env_file: Path, name: str, value: str) -> None:
    with pytest.raises(MixedSettingsError, match=rf"^{name} ") as error:
        refuse_mixed_settings(env_file, {name: value})
    assert "secret" not in str(error.value)
    assert "sk-inherited" not in str(error.value)


@pytest.mark.parametrize(
    "environment",
    [
        {},
        {"DATABASE_URL": CLONE},
        {"DATABASE_URL": f"{MAIN}_test"},  # what the tests do, also for the scripts they start
        {"LLM_API_KEY": ""},  # turns the LLM off
        {"LLM_MODEL": "other", "POSTGRES_PORT": "5434"},
    ],
)
def test_harmless_environments_are_fine(env_file: Path, environment: dict[str, str]) -> None:
    refuse_mixed_settings(env_file, environment)


def test_without_an_env_file_the_environment_is_used(tmp_path: Path) -> None:
    refuse_mixed_settings(tmp_path / ".env", {"DATABASE_URL": MAIN, "LLM_API_KEY": "sk"})


def test_a_setting_that_the_file_leaves_out_may_come_from_the_environment(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text("POSTGRES_PORT=5444\n", encoding="utf-8")
    refuse_mixed_settings(tmp_path / ".env", {"DATABASE_URL": MAIN})
