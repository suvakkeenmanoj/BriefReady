"""Tests for backend .env path resolution, env overrides, and settings caching."""

from pathlib import Path

import pytest

from app.core.config import BACKEND_ENV_FILE, Settings, get_settings


def test_backend_env_file_points_to_backend_directory() -> None:
    """BACKEND_ENV_FILE resolves to <repo>/backend/.env regardless of cwd."""
    expected_path = Path(__file__).resolve().parents[1] / ".env"
    assert BACKEND_ENV_FILE == expected_path


def test_settings_load_backend_env_regardless_of_working_directory(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Settings resolve backend/.env even when cwd is outside backend/."""
    if not BACKEND_ENV_FILE.exists():
        pytest.skip("backend/.env is not present in this environment.")

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.chdir(tmp_path)

    settings = Settings()

    assert settings.gemini_api_key is not None
    assert bool(settings.gemini_api_key.get_secret_value().strip()) is True
    assert bool(settings.gemini_model.strip()) is True


def test_process_env_vars_override_backend_env_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Explicit process environment variables take precedence over .env values."""
    custom_env = tmp_path / ".env"
    custom_env.write_text(
        "GEMINI_API_KEY=dotenv-key-value\nGEMINI_MODEL=dotenv-model\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "process-override-key")
    monkeypatch.setenv("GEMINI_MODEL", "process-override-model")

    settings = Settings(_env_file=custom_env)

    assert settings.gemini_api_key is not None
    assert settings.gemini_api_key.get_secret_value() == "process-override-key"
    assert settings.gemini_model == "process-override-model"


def test_get_settings_caches_instance_until_cleared(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """get_settings() returns a cached Settings instance."""
    get_settings.cache_clear()
    monkeypatch.setenv("GEMINI_MODEL", "cached-test-model")
    first = get_settings()
    second = get_settings()

    assert first is second
    assert first.gemini_model == "cached-test-model"

    get_settings.cache_clear()


def test_gemini_models_list_parses_deduplicates_and_preserves_single_model_compat(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GEMINI_MODELS parses ordered unique models while falling back to GEMINI_MODEL when unset."""
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.5-flash")
    monkeypatch.delenv("GEMINI_MODELS", raising=False)
    single_settings = Settings(_env_file=None)
    assert single_settings.resolved_gemini_models() == ["gemini-3.5-flash"]

    monkeypatch.setenv(
        "GEMINI_MODELS",
        " gemini-3.5-flash-lite , gemini-3.1-flash-lite , gemini-3.5-flash-lite ",
    )
    multi_settings = Settings(_env_file=None)
    assert multi_settings.gemini_models == ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
    assert multi_settings.resolved_gemini_models() == [
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
    ]
