"""Tests for FastAPI health, security middleware, and error handling."""

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings
from app.main import create_app


def test_health_returns_ok_without_exposing_secrets(client: TestClient) -> None:
    """GET /health returns service metadata and never leaks credentials."""
    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body == {
        "status": "ok",
        "app_name": "BriefReady Test API",
        "environment": "test",
    }
    assert "dummy-test-key" not in response.text


def test_cors_allows_configured_origin_and_blocks_unknown_origin(client: TestClient) -> None:
    """Configured CORS origins are echoed; unconfigured origins are not allowed."""
    allowed_resp = client.options(
        "/health",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert allowed_resp.headers.get("access-control-allow-origin") == "http://localhost:3000"
    assert allowed_resp.headers.get("access-control-allow-credentials") is None

    disallowed_resp = client.options(
        "/health",
        headers={
            "Origin": "https://untrusted.example",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert "access-control-allow-origin" not in disallowed_resp.headers


def test_request_body_exceeding_limit_returns_413(client: TestClient) -> None:
    """Requests larger than max_body_bytes are rejected with HTTP 413."""
    oversized_payload = {"data": "x" * 3000}

    response = client.post("/nonexistent", json=oversized_payload)

    assert response.status_code == 413
    body = response.json()
    assert body["error_code"] == "payload_too_large"


def test_settings_reject_wildcard_cors_and_do_not_hardcode_gemini_model() -> None:
    """Settings forbid wildcard CORS and leave gemini_model configurable."""
    default_settings = Settings(_env_file=None)
    assert default_settings.gemini_model == ""
    assert default_settings.debug is False

    with pytest.raises(ValueError, match="Wildcard"):
        Settings(_env_file=None, cors_origins="*")


def test_settings_mask_gemini_api_key_in_repr_and_dump(test_settings: Settings) -> None:
    """SecretStr keeps the Gemini API key out of string representations."""
    assert "dummy-test-key" not in repr(test_settings)
    assert "dummy-test-key" not in str(test_settings.gemini_api_key)


def test_unhandled_exception_returns_sanitized_500_error(test_settings: Settings) -> None:
    """Unhandled server errors return ErrorResponse without stack traces."""
    app: FastAPI = create_app(test_settings)

    @app.get("/boom")
    def trigger_boom() -> None:
        raise RuntimeError("sensitive internal trace")

    with TestClient(app, raise_server_exceptions=False) as test_client:
        response = test_client.get("/boom")

    assert response.status_code == 500
    body = response.json()
    assert body == {
        "error_code": "internal_error",
        "message": "An unexpected server error occurred.",
        "details": [],
    }
    assert "sensitive internal trace" not in response.text
