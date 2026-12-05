"""Unit tests for the server-side GeminiRequirementExtractor service."""

import asyncio
import json
import logging
from types import SimpleNamespace

from google.genai import errors as genai_errors
from google.genai import types as genai_types
import httpx
import pytest

from app.core.config import Settings
from app.schemas import RequirementStatus
from app.services.gemini_client import (
    GeminiIntegrationError,
    GeminiRequirementExtractor,
    _build_default_client,
    _compute_timeout_ms,
    _managed_async_client,
)


def _settings(**overrides) -> Settings:
    defaults = {
        "_env_file": None,
        "gemini_api_key": "super-secret-gemini-key",
        "gemini_model": "gemini-3.5-flash",
        "gemini_timeout_seconds": 5.0,
    }
    defaults.update(overrides)
    return Settings(**defaults)


def _make_fake_client(handler):
    class _AsyncModels:
        def __init__(self) -> None:
            self.calls: list[dict] = []

        async def generate_content(self, *, model: str, contents: str, config) -> object:
            self.calls.append({"model": model, "contents": contents, "config": config})
            return await handler(model=model, contents=contents, config=config)

    async_models = _AsyncModels()
    client = SimpleNamespace(aio=SimpleNamespace(models=async_models), calls=async_models.calls)
    return client


def test_extract_succeeds_with_single_structured_call() -> None:
    """Extractor invokes Gemini once with structured config and validates JSON output."""
    payload = {
        "requirements": [
            {
                "id": "req-1",
                "title": "Booking form",
                "description": "Allow patients to book online.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "online booking form",
            }
        ],
        "clarification_questions": [],
    }

    async def fake_generate(**_):
        return SimpleNamespace(text=json.dumps(payload))

    fake_client = _make_fake_client(fake_generate)
    extractor = GeminiRequirementExtractor(_settings(), client_factory=lambda _: fake_client)

    result = asyncio.run(extractor.extract("Need an online booking form for our clinic."))

    assert len(fake_client.calls) == 1
    call = fake_client.calls[0]
    assert call["model"] == "gemini-3.5-flash"
    assert call["config"].response_mime_type == "application/json"
    assert "<client_request>" in call["contents"]
    assert result.requirements[0].proposed_status == RequirementStatus.CONFIRMED
    assert result.requirements[0].evidence_quote == "online booking form"


@pytest.mark.parametrize(
    "overrides",
    [
        {"gemini_api_key": None},
        {"gemini_api_key": "   "},
        {"gemini_model": ""},
        {"gemini_model": "   "},
    ],
)
def test_extract_fails_safely_when_key_or_model_missing(overrides: dict) -> None:
    """Missing API key or model configuration raises sanitized 503 error."""
    extractor = GeminiRequirementExtractor(_settings(**overrides))

    with pytest.raises(GeminiIntegrationError) as exc_info:
        asyncio.run(extractor.extract("Need a web portal for customer onboarding."))

    assert exc_info.value.status_code == 503
    assert exc_info.value.error_code == "ai_not_configured"


@pytest.mark.parametrize("raw_text", [None, "", "   \n\t ", "{not-json", '{"requirements": [', '{"requirements": [{"title": "x", "description": "y", "proposed_status": "BOGUS"}]}'])
def test_extract_rejects_empty_malformed_and_invalid_structured_output(raw_text: str | None) -> None:
    """Empty, malformed JSON, or schema-invalid responses raise ai_response_invalid (502)."""
    async def fake_generate(**_):
        return SimpleNamespace(text=raw_text)

    fake_client = _make_fake_client(fake_generate)
    extractor = GeminiRequirementExtractor(_settings(), client_factory=lambda _: fake_client)

    with pytest.raises(GeminiIntegrationError) as exc_info:
        asyncio.run(extractor.extract("Build an e-commerce store for handmade soaps."))

    assert exc_info.value.status_code == 502
    assert exc_info.value.error_code == "ai_response_invalid"


def test_extract_handles_httpx_timeout_and_anyio_deadline() -> None:
    """Timeouts from httpx or anyio deadline produce sanitized 504 ai_timeout error."""
    async def raise_httpx_timeout(**_):
        raise httpx.ReadTimeout("timed out")

    extractor = GeminiRequirementExtractor(
        _settings(),
        client_factory=lambda _: _make_fake_client(raise_httpx_timeout),
    )
    with pytest.raises(GeminiIntegrationError) as exc_info:
        asyncio.run(extractor.extract("Build an inventory management portal."))
    assert exc_info.value.status_code == 504
    assert exc_info.value.error_code == "ai_timeout"

    async def hang_forever(**_):
        await asyncio.sleep(1.0)
        return SimpleNamespace(text="{}")

    fast_timeout_extractor = GeminiRequirementExtractor(
        _settings(gemini_timeout_seconds=0.05),
        client_factory=lambda _: _make_fake_client(hang_forever),
    )
    with pytest.raises(GeminiIntegrationError) as exc_info2:
        asyncio.run(fast_timeout_extractor.extract("Build an inventory management portal."))
    assert exc_info2.value.status_code == 504
    assert exc_info2.value.error_code == "ai_timeout"


def test_extract_handles_429_rate_limit() -> None:
    """Gemini 429 APIError maps to sanitized 429 rate_limited error."""
    async def raise_rate_limit(**_):
        raise genai_errors.APIError(
            429,
            {"error": {"code": 429, "message": "Quota exceeded", "status": "RESOURCE_EXHAUSTED"}},
        )

    extractor = GeminiRequirementExtractor(
        _settings(),
        client_factory=lambda _: _make_fake_client(raise_rate_limit),
    )

    with pytest.raises(GeminiIntegrationError) as exc_info:
        asyncio.run(extractor.extract("Build an employee onboarding dashboard."))

    assert exc_info.value.status_code == 429
    assert exc_info.value.error_code == "rate_limited"


def test_extract_handles_upstream_api_error_without_leaking_secrets_or_user_text(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Provider failures never expose API keys, raw provider messages, or client text."""
    secret_key = "super-secret-gemini-key"
    sensitive_request = "CONFIDENTIAL_CLIENT_PAYLOAD_ABC123 build an internal payroll app"

    async def raise_upstream(**_):
        raise genai_errors.APIError(
            503,
            {"error": {"code": 503, "message": f"Upstream debug {secret_key}", "status": "UNAVAILABLE"}},
        )

    extractor = GeminiRequirementExtractor(
        _settings(gemini_api_key=secret_key),
        client_factory=lambda _: _make_fake_client(raise_upstream),
    )

    with caplog.at_level(logging.DEBUG):
        with pytest.raises(GeminiIntegrationError) as exc_info:
            asyncio.run(extractor.extract(sensitive_request))

    assert exc_info.value.status_code == 502
    assert exc_info.value.error_code == "ai_service_unavailable"
    assert secret_key not in exc_info.value.message
    assert "CONFIDENTIAL_CLIENT_PAYLOAD_ABC123" not in exc_info.value.message
    assert secret_key not in caplog.text
    assert "CONFIDENTIAL_CLIENT_PAYLOAD_ABC123" not in caplog.text


@pytest.mark.parametrize(
    ("timeout_seconds", "expected_ms"),
    [
        (30.0, 30000),
        (0.25, 250),
        (0.05, 50),
        (0.001, 1),
        (0.0002, 1),
    ],
)
def test_compute_timeout_ms_respects_configured_subsecond_and_standard_values(
    timeout_seconds: float,
    expected_ms: int,
) -> None:
    """SDK timeout preserves sub-second values without a 1-second floor or 0ms disablement."""
    assert _compute_timeout_ms(timeout_seconds) == expected_ms

    client = _build_default_client(_settings(gemini_timeout_seconds=timeout_seconds))
    try:
        assert client._api_client._http_options.timeout == expected_ms
    finally:
        asyncio.run(client.aio.aclose())
        client.close()


def test_managed_async_client_closes_real_sdk_async_and_sync_transports() -> None:
    """Real google-genai client closes both async and sync httpx transports on exit."""
    client = _build_default_client(_settings(gemini_timeout_seconds=0.5))

    async def exercise() -> None:
        async with _managed_async_client(client) as aio_client:
            assert aio_client is client.aio
            assert client._api_client._async_httpx_client.is_closed is False
            assert client._api_client._httpx_client.is_closed is False

    asyncio.run(exercise())

    assert client._api_client._async_httpx_client.is_closed is True
    assert client._api_client._httpx_client.is_closed is True


@pytest.mark.parametrize("outcome", ["success", "timeout", "api_error"])
def test_extract_closes_async_and_sync_client_resources_on_every_outcome(
    outcome: str,
) -> None:
    """Extractor exits client.aio context manager and closes client on success, timeout, or error."""
    events: list[str] = []

    class _TrackedAsyncModels:
        async def generate_content(self, **_):
            if outcome == "timeout":
                await asyncio.sleep(1.0)
            if outcome == "api_error":
                raise genai_errors.APIError(
                    503,
                    {"error": {"code": 503, "message": "Unavailable", "status": "UNAVAILABLE"}},
                )
            return SimpleNamespace(text=json.dumps({"requirements": [], "clarification_questions": []}))

    class _TrackedAio:
        def __init__(self) -> None:
            self.models = _TrackedAsyncModels()

        async def __aenter__(self):
            events.append("aenter")
            return self

        async def __aexit__(self, exc_type, exc, tb) -> None:
            events.append(f"aexit:{exc_type.__name__ if exc_type else 'none'}")

    class _TrackedClient:
        def __init__(self) -> None:
            self.aio = _TrackedAio()

        def close(self) -> None:
            events.append("close")

    extractor = GeminiRequirementExtractor(
        _settings(gemini_timeout_seconds=0.05),
        client_factory=lambda _: _TrackedClient(),
    )

    if outcome == "success":
        result = asyncio.run(extractor.extract("Build an appointment booking website."))
        assert result.requirements == []
        assert events == ["aenter", "aexit:none", "close"]
    elif outcome == "timeout":
        with pytest.raises(GeminiIntegrationError) as exc_info:
            asyncio.run(extractor.extract("Build an appointment booking website."))
        assert exc_info.value.error_code == "ai_timeout"
        assert events == ["aenter", "aexit:TimeoutError", "close"]
    else:
        with pytest.raises(GeminiIntegrationError) as exc_info:
            asyncio.run(extractor.extract("Build an appointment booking website."))
        assert exc_info.value.error_code == "ai_service_unavailable"
        assert events == ["aenter", "aexit:APIError", "close"]


def test_managed_async_client_falls_back_to_aclose_when_context_manager_absent() -> None:
    """Clients with aclose() but no __aenter__/__aexit__ are still closed cleanly."""
    events: list[str] = []

    class _AcloseOnlyAio:
        async def aclose(self) -> None:
            events.append("aclose")

    class _FakeClient:
        def __init__(self) -> None:
            self.aio = _AcloseOnlyAio()

        def close(self) -> None:
            events.append("close")

    async def exercise() -> None:
        async with _managed_async_client(_FakeClient()):
            events.append("inside")

    asyncio.run(exercise())

    assert events == ["inside", "aclose", "close"]


def test_extract_maps_provider_504_and_deadline_exceeded_to_504_ai_timeout(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Provider-side 504 / DEADLINE_EXCEEDED errors map to 504 ai_timeout, not 502."""
    secret_key = "super-secret-gemini-key"
    sensitive_request = "PRIVATE_CHOCOLATE_ORDER_BRIEF"

    async def raise_provider_504(**_):
        raise genai_errors.ServerError(
            504,
            {"error": {"code": 504, "message": f"Gateway timeout {secret_key}", "status": "DEADLINE_EXCEEDED"}},
        )

    extractor = GeminiRequirementExtractor(
        _settings(gemini_api_key=secret_key),
        client_factory=lambda _: _make_fake_client(raise_provider_504),
    )

    with caplog.at_level(logging.INFO):
        with pytest.raises(GeminiIntegrationError) as exc_info:
            asyncio.run(extractor.extract(sensitive_request, request_id="reqtrace504"))

    assert exc_info.value.status_code == 504
    assert exc_info.value.error_code == "ai_timeout"
    assert "timed out" in exc_info.value.message.lower()
    assert "reqtrace504" in caplog.text
    assert "provider_status=504" in caplog.text
    assert "error_category=provider_timeout" in caplog.text
    assert secret_key not in caplog.text
    assert sensitive_request not in caplog.text


def test_extract_distinguishes_auth_failure_and_sets_bounded_thinking_for_gemini_3() -> None:
    """Gemini 3.x enables ThinkingLevel.LOW + AFC disable, and 401/403 gives sanitized auth error."""
    async def fake_ok(**_):
        return SimpleNamespace(text=json.dumps({"requirements": [], "clarification_questions": []}))

    g3_client = _make_fake_client(fake_ok)
    asyncio.run(
        GeminiRequirementExtractor(
            _settings(gemini_model="gemini-3.5-flash"),
            client_factory=lambda _: g3_client,
        ).extract("Build a chocolate storefront website.")
    )
    g3_config = g3_client.calls[0]["config"]
    assert g3_config.automatic_function_calling.disable is True
    assert g3_config.thinking_config.thinking_level == genai_types.ThinkingLevel.LOW

    g2_client = _make_fake_client(fake_ok)
    asyncio.run(
        GeminiRequirementExtractor(
            _settings(gemini_model="gemini-2.0-flash"),
            client_factory=lambda _: g2_client,
        ).extract("Build a chocolate storefront website.")
    )
    assert g2_client.calls[0]["config"].thinking_config is None

    async def raise_auth(**_):
        raise genai_errors.APIError(
            403,
            {"error": {"code": 403, "message": "API key invalid", "status": "PERMISSION_DENIED"}},
        )

    with pytest.raises(GeminiIntegrationError) as exc_info:
        asyncio.run(
            GeminiRequirementExtractor(
                _settings(),
                client_factory=lambda _: _make_fake_client(raise_auth),
            ).extract("Build a chocolate storefront website.")
        )
    assert exc_info.value.status_code == 502
    assert "authentication" in exc_info.value.message.lower()


def test_default_timeout_coordinated_and_bounded_transient_retry_recovers() -> None:
    """Default 45s timeout matches frontend budget and fast 503/504 recovers cleanly with at most 1 retry."""
    default_settings = Settings(_env_file=None, gemini_api_key="dummy", gemini_model="gemini-3.5-flash")
    assert default_settings.gemini_timeout_seconds == 45.0

    attempts = 0

    async def transient_504_then_ok(**_):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise genai_errors.ServerError(
                504,
                {"error": {"code": 504, "message": "Temporary gateway timeout", "status": "DEADLINE_EXCEEDED"}},
            )
        return SimpleNamespace(text=json.dumps({"requirements": [], "clarification_questions": []}))

    fake_client = _make_fake_client(transient_504_then_ok)
    result = asyncio.run(
        GeminiRequirementExtractor(
            _settings(gemini_timeout_seconds=45.0),
            client_factory=lambda _: fake_client,
            retry_backoff_seconds=0.0,
        ).extract("Build a B2B SaaS project management platform.")
    )
    assert attempts == 2
    assert result.requirements == []


def test_non_retryable_errors_and_insufficient_budget_never_retry() -> None:
    """429, 403, client timeouts, and low-budget 504 never consume extra quota via retries."""
    for error_factory in (
        lambda: genai_errors.APIError(
            429, {"error": {"code": 429, "message": "Quota exceeded", "status": "RESOURCE_EXHAUSTED"}}
        ),
        lambda: genai_errors.APIError(
            403, {"error": {"code": 403, "message": "Forbidden", "status": "PERMISSION_DENIED"}}
        ),
        lambda: httpx.ReadTimeout("client timeout"),
    ):
        attempts = 0

        async def fail_once(factory=error_factory, **_):
            nonlocal attempts
            attempts += 1
            raise factory()

        with pytest.raises(GeminiIntegrationError):
            asyncio.run(
                GeminiRequirementExtractor(
                    _settings(gemini_timeout_seconds=45.0),
                    client_factory=lambda _: _make_fake_client(fail_once),
                    retry_backoff_seconds=0.0,
                ).extract("Build a SaaS project management workspace.")
            )
        assert attempts == 1

    # 504 with insufficient remaining budget (e.g. 5s total < 12s minimum retry headroom) also stays 1 call
    low_budget_attempts = 0

    async def fail_504(**_):
        nonlocal low_budget_attempts
        low_budget_attempts += 1
        raise genai_errors.ServerError(
            504,
            {"error": {"code": 504, "message": "Deadline exceeded", "status": "DEADLINE_EXCEEDED"}},
        )

    with pytest.raises(GeminiIntegrationError) as exc_info:
        asyncio.run(
            GeminiRequirementExtractor(
                _settings(gemini_timeout_seconds=5.0),
                client_factory=lambda _: _make_fake_client(fail_504),
                retry_backoff_seconds=0.0,
            ).extract("Build a SaaS project management workspace.")
        )
    assert exc_info.value.status_code == 504
    assert low_budget_attempts == 1
