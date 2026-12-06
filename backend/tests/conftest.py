"""Shared pytest fixtures for BriefReady backend tests."""

from collections.abc import Generator

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings, get_settings
from app.main import create_app
from app.services.gemini_client import reset_default_model_cooldowns


@pytest.fixture(autouse=True)
def _reset_gemini_model_cooldowns() -> Generator[None, None, None]:
    """Isolate in-memory Gemini quota cooldown state across test cases."""
    reset_default_model_cooldowns()
    yield
    reset_default_model_cooldowns()


@pytest.fixture
def test_settings() -> Settings:
    """Provide isolated test settings without reading local secret files."""
    return Settings(
        _env_file=None,
        app_name="BriefReady Test API",
        app_env="test",
        debug=False,
        cors_origins=["http://localhost:3000"],
        allowed_hosts=["testserver", "localhost"],
        max_body_bytes=2048,
        gemini_api_key="dummy-test-key",
        gemini_model="configured-test-model",
    )


@pytest.fixture
def app(test_settings: Settings) -> Generator[FastAPI, None, None]:
    """Provide a configured FastAPI test application."""
    application = create_app(test_settings)
    application.dependency_overrides[get_settings] = lambda: test_settings
    yield application
    application.dependency_overrides.clear()


@pytest.fixture
def client(app: FastAPI) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient."""
    with TestClient(app) as test_client:
        yield test_client
