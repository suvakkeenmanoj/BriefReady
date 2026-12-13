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
from app.schemas.brief import (
    ClarificationResolutionStatus,
    ExtractedAnalysisPayload,
    ExtractedClarificationPayload,
    RequirementChangeStatus,
)
from app.services.gemini_client import (
    VERIFIED_STRUCTURED_MODEL_ORDER,
    GeminiIntegrationError,
    GeminiRequirementExtractor,
    ModelCooldownRegistry,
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


def _valid_payload(title: str = "Booking portal") -> str:
    return json.dumps(
        {
            "requirements": [
                {
                    "id": "req-1",
                    "title": title,
                    "description": f"Build {title}.",
                    "proposed_status": "CONFIRMED",
                    "evidence_quote": "online booking portal",
                }
            ],
            "clarification_questions": [],
        }
    )


def test_extract_multi_model_uses_primary_without_calling_fallback(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """When primary succeeds in a multi-model list, fallback models are not invoked."""
    models = list(VERIFIED_STRUCTURED_MODEL_ORDER)

    async def succeed_primary(**_):
        return SimpleNamespace(text=_valid_payload("Primary success"))

    fake_client = _make_fake_client(succeed_primary)
    extractor = GeminiRequirementExtractor(
        _settings(gemini_model="", gemini_models=models),
        client_factory=lambda _: fake_client,
    )

    with caplog.at_level(logging.INFO):
        result = asyncio.run(extractor.extract("Need an online booking portal."))

    assert result.requirements[0].title == "Primary success"
    assert [call["model"] for call in fake_client.calls] == ["gemini-3.5-flash-lite"]
    assert extractor.last_extraction_info is not None
    assert extractor.last_extraction_info.selected_model == "gemini-3.5-flash-lite"
    assert extractor.last_extraction_info.fallback_used is False
    assert "model=gemini-3.5-flash-lite" in caplog.text


def test_extract_falls_back_on_429_and_marks_primary_exhausted(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """HTTP 429 marks primary temporarily exhausted and falls back immediately to next model."""
    now = 1000.0
    registry = ModelCooldownRegistry(clock=lambda: now)

    async def fail_primary_429(model: str, **_):
        if model == "gemini-3.5-flash-lite":
            raise genai_errors.APIError(
                429,
                {"error": {"code": 429, "message": "Quota exceeded", "status": "RESOURCE_EXHAUSTED"}},
            )
        return SimpleNamespace(text=_valid_payload("Fallback succeeded"))

    fake_client = _make_fake_client(fail_primary_429)
    extractor = GeminiRequirementExtractor(
        _settings(
            gemini_model="",
            gemini_models=["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"],
            gemini_model_cooldown_seconds=120.0,
        ),
        client_factory=lambda _: fake_client,
        cooldown_registry=registry,
    )

    with caplog.at_level(logging.INFO):
        result = asyncio.run(extractor.extract("Need an online booking portal.", request_id="fb429"))

    assert result.requirements[0].title == "Fallback succeeded"
    assert [call["model"] for call in fake_client.calls] == [
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
    ]
    assert registry.is_in_cooldown("super-secret-gemini-key", "gemini-3.5-flash-lite") is True
    assert registry.is_in_cooldown("super-secret-gemini-key", "gemini-3.1-flash-lite") is False
    assert extractor.last_extraction_info is not None
    assert extractor.last_extraction_info.selected_model == "gemini-3.1-flash-lite"
    assert extractor.last_extraction_info.attempted_models == (
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
    )
    assert extractor.last_extraction_info.fallback_used is True
    assert "stage=gemini_model_fallback" in caplog.text


def test_extract_handles_multiple_models_returning_429() -> None:
    """429 cascades across models; recovers if final succeeds or raises 429 if all exhaust."""
    now = 500.0
    registry = ModelCooldownRegistry(clock=lambda: now)

    async def two_429_then_ok(model: str, **_):
        if model in {"model-a", "model-b"}:
            raise genai_errors.APIError(
                429,
                {"error": {"code": 429, "message": "Quota exceeded", "status": "RESOURCE_EXHAUSTED"}},
            )
        return SimpleNamespace(text=_valid_payload("Third model succeeded"))

    fake_client = _make_fake_client(two_429_then_ok)
    result = asyncio.run(
        GeminiRequirementExtractor(
            _settings(gemini_model="", gemini_models=["model-a", "model-b", "model-c"]),
            client_factory=lambda _: fake_client,
            cooldown_registry=registry,
        ).extract("Need an online booking portal.")
    )
    assert result.requirements[0].title == "Third model succeeded"
    assert [c["model"] for c in fake_client.calls] == ["model-a", "model-b", "model-c"]

    # When all configured models return 429, extractor fails cleanly with 429 rate_limited
    registry2 = ModelCooldownRegistry(clock=lambda: now)

    async def all_429(**_):
        raise genai_errors.APIError(
            429,
            {"error": {"code": 429, "message": "Quota exceeded", "status": "RESOURCE_EXHAUSTED"}},
        )

    all_429_client = _make_fake_client(all_429)
    with pytest.raises(GeminiIntegrationError) as exc_info:
        asyncio.run(
            GeminiRequirementExtractor(
                _settings(
                    gemini_model="",
                    gemini_models=["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"],
                ),
                client_factory=lambda _: all_429_client,
                cooldown_registry=registry2,
            ).extract("Need an online booking portal.")
        )
    assert exc_info.value.status_code == 429
    assert exc_info.value.error_code == "rate_limited"
    assert [c["model"] for c in all_429_client.calls] == [
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
    ]


@pytest.mark.parametrize(
    ("status_code", "grpc_status"),
    [
        (503, "UNAVAILABLE"),
        (504, "DEADLINE_EXCEEDED"),
    ],
)
def test_extract_retries_503_and_504_then_falls_back(
    status_code: int,
    grpc_status: str,
) -> None:
    """503 and 504 perform at most 1 retry on primary, then fall back to the secondary model."""
    async def primary_fails_then_secondary_ok(model: str, **_):
        if model == "gemini-3.5-flash-lite":
            raise genai_errors.ServerError(
                status_code,
                {"error": {"code": status_code, "message": "Transient error", "status": grpc_status}},
            )
        return SimpleNamespace(text=_valid_payload("Secondary recovered"))

    fake_client = _make_fake_client(primary_fails_then_secondary_ok)
    extractor = GeminiRequirementExtractor(
        _settings(
            gemini_model="",
            gemini_models=["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"],
            gemini_timeout_seconds=45.0,
        ),
        client_factory=lambda _: fake_client,
        max_transient_retries=1,
        retry_backoff_seconds=0.0,
    )

    result = asyncio.run(extractor.extract("Need an online booking portal."))
    assert result.requirements[0].title == "Secondary recovered"
    # Primary attempted twice (initial + 1 bounded retry), then fell back once to secondary
    assert [call["model"] for call in fake_client.calls] == [
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
    ]


def test_extract_400_does_not_fallback_and_logs_sanitized_provider_diagnostics(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """HTTP 400 stops immediately without fallback and logs sanitized provider details safely."""
    secret_key = "super-secret-gemini-key"
    sensitive_request = "CONFIDENTIAL_CLIENT_NAME_XYZ build an online booking portal"

    async def fail_400(**_):
        raise genai_errors.ClientError(
            400,
            {
                "error": {
                    "code": 400,
                    "message": f"Invalid argument: schema unsupported near {secret_key}\nline2",
                    "status": "INVALID_ARGUMENT",
                }
            },
        )

    fake_client = _make_fake_client(fail_400)
    extractor = GeminiRequirementExtractor(
        _settings(
            gemini_api_key=secret_key,
            gemini_model="",
            gemini_models=["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"],
            gemini_timeout_seconds=45.0,
        ),
        client_factory=lambda _: fake_client,
    )

    with caplog.at_level(logging.WARNING):
        with pytest.raises(GeminiIntegrationError) as exc_info:
            asyncio.run(extractor.extract(sensitive_request, request_id="badreq400"))

    assert exc_info.value.status_code == 502
    assert exc_info.value.error_code == "ai_service_unavailable"
    assert [call["model"] for call in fake_client.calls] == ["gemini-3.5-flash-lite"]
    assert "provider_status=400" in caplog.text
    assert "provider_api_status=INVALID_ARGUMENT" in caplog.text
    assert "error_category=invalid_provider_request" in caplog.text
    assert "[REDACTED]" in caplog.text
    assert secret_key not in caplog.text
    assert secret_key not in exc_info.value.message
    assert "CONFIDENTIAL_CLIENT_NAME_XYZ" not in caplog.text
    assert "CONFIDENTIAL_CLIENT_NAME_XYZ" not in exc_info.value.message


@pytest.mark.parametrize(
    ("code", "status"),
    [
        (401, "UNAUTHENTICATED"),
        (403, "PERMISSION_DENIED"),
    ],
)
def test_extract_401_and_403_stop_immediately_without_fallback(code: int, status: str) -> None:
    """Auth/permission failures (401/403) never retry or fall back across models."""
    async def fail_auth(**_):
        raise genai_errors.ClientError(
            code,
            {"error": {"code": code, "message": "Auth rejected", "status": status}},
        )

    fake_client = _make_fake_client(fail_auth)
    extractor = GeminiRequirementExtractor(
        _settings(
            gemini_model="",
            gemini_models=["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"],
            gemini_timeout_seconds=45.0,
        ),
        client_factory=lambda _: fake_client,
    )

    with pytest.raises(GeminiIntegrationError) as exc_info:
        asyncio.run(extractor.extract("Need an online booking portal."))

    assert exc_info.value.status_code == 502
    assert exc_info.value.error_code == "ai_service_unavailable"
    assert "authentication" in exc_info.value.message.lower()
    assert [call["model"] for call in fake_client.calls] == ["gemini-3.5-flash-lite"]


def test_extract_invalid_structured_output_allows_at_most_one_controlled_fallback() -> None:
    """Invalid JSON allows at most 1 fallback model attempt, then stops if that also fails."""
    async def primary_bad_secondary_good(model: str, **_):
        if model == "model-1":
            return SimpleNamespace(text="{not-valid-json")
        return SimpleNamespace(text=_valid_payload("Recovered on model-2"))

    client_ok = _make_fake_client(primary_bad_secondary_good)
    result = asyncio.run(
        GeminiRequirementExtractor(
            _settings(gemini_model="", gemini_models=["model-1", "model-2", "model-3"]),
            client_factory=lambda _: client_ok,
        ).extract("Need an online booking portal.")
    )
    assert result.requirements[0].title == "Recovered on model-2"
    assert [c["model"] for c in client_ok.calls] == ["model-1", "model-2"]

    async def always_bad_json(**_):
        return SimpleNamespace(text="still invalid json")

    client_fail = _make_fake_client(always_bad_json)
    with pytest.raises(GeminiIntegrationError) as exc_info:
        asyncio.run(
            GeminiRequirementExtractor(
                _settings(gemini_model="", gemini_models=["model-1", "model-2", "model-3"]),
                client_factory=lambda _: client_fail,
            ).extract("Need an online booking portal.")
        )
    assert exc_info.value.status_code == 502
    assert exc_info.value.error_code == "ai_response_invalid"
    # Stops after at most 1 controlled fallback (model-1 + model-2); model-3 is NOT called
    assert [c["model"] for c in client_fail.calls] == ["model-1", "model-2"]


def test_exhausted_model_skipped_on_subsequent_requests_and_expires_cleanly() -> None:
    """Exhausted primary is skipped until cooldown expires, then automatically restored."""
    current_time = 100.0
    registry = ModelCooldownRegistry(clock=lambda: current_time)
    primary_should_429 = True

    async def handler(model: str, **_):
        if model == "gemini-3.5-flash-lite" and primary_should_429:
            raise genai_errors.APIError(
                429,
                {"error": {"code": 429, "message": "Quota exceeded", "status": "RESOURCE_EXHAUSTED"}},
            )
        return SimpleNamespace(text=_valid_payload(f"Served by {model}"))

    fake_client = _make_fake_client(handler)
    settings = _settings(
        gemini_model="",
        gemini_models=["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"],
        gemini_model_cooldown_seconds=60.0,
    )

    # Request 1: primary hits 429 -> fallback succeeds
    ext1 = GeminiRequirementExtractor(settings, client_factory=lambda _: fake_client, cooldown_registry=registry)
    res1 = asyncio.run(ext1.extract("Need an online booking portal."))
    assert res1.requirements[0].title == "Served by gemini-3.1-flash-lite"
    assert [c["model"] for c in fake_client.calls] == [
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
    ]

    # Request 2 at +30s (separate extractor instance sharing registry): primary is skipped
    current_time += 30.0
    fake_client.calls.clear()
    ext2 = GeminiRequirementExtractor(settings, client_factory=lambda _: fake_client, cooldown_registry=registry)
    res2 = asyncio.run(ext2.extract("Need an online booking portal."))
    assert res2.requirements[0].title == "Served by gemini-3.1-flash-lite"
    assert [c["model"] for c in fake_client.calls] == ["gemini-3.1-flash-lite"]
    assert ext2.last_extraction_info is not None
    assert ext2.last_extraction_info.skipped_models == ("gemini-3.5-flash-lite",)

    # If secondary also exhausts, request while both in cooldown fails fast with 0 API calls
    registry.mark_exhausted("super-secret-gemini-key", "gemini-3.1-flash-lite", 60.0)
    fake_client.calls.clear()
    with pytest.raises(GeminiIntegrationError) as exc_info:
        asyncio.run(ext2.extract("Need an online booking portal."))
    assert exc_info.value.status_code == 429
    assert exc_info.value.error_code == "rate_limited"
    assert fake_client.calls == []

    # Advance clock past cooldown expiry -> primary is attempted again and succeeds
    current_time += 61.0
    primary_should_429 = False
    fake_client.calls.clear()
    ext3 = GeminiRequirementExtractor(settings, client_factory=lambda _: fake_client, cooldown_registry=registry)
    res3 = asyncio.run(ext3.extract("Need an online booking portal."))
    assert res3.requirements[0].title == "Served by gemini-3.5-flash-lite"
    assert [c["model"] for c in fake_client.calls] == ["gemini-3.5-flash-lite"]
    assert ext3.last_extraction_info is not None
    assert ext3.last_extraction_info.fallback_used is False


def test_all_verified_fallback_models_preserve_extracted_analysis_schema_and_config() -> None:
    """Every verified model receives identical ExtractedAnalysisPayload schema and extraction config."""
    assert VERIFIED_STRUCTURED_MODEL_ORDER == ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite")

    async def fail_first_succeed_second(model: str, **_):
        if model == "gemini-3.5-flash-lite":
            raise genai_errors.APIError(
                429,
                {"error": {"code": 429, "message": "Quota exceeded", "status": "RESOURCE_EXHAUSTED"}},
            )
        return SimpleNamespace(text=_valid_payload())

    fake_client = _make_fake_client(fail_first_succeed_second)
    extractor = GeminiRequirementExtractor(
        _settings(gemini_model="", gemini_models=list(VERIFIED_STRUCTURED_MODEL_ORDER)),
        client_factory=lambda _: fake_client,
        cooldown_registry=ModelCooldownRegistry(),
    )

    asyncio.run(extractor.extract("Need an online booking portal."))

    assert len(fake_client.calls) == 2
    for call in fake_client.calls:
        cfg = call["config"]
        assert cfg.response_mime_type == "application/json"
        assert cfg.response_schema is ExtractedAnalysisPayload
        assert cfg.temperature == 0.0
        assert cfg.automatic_function_calling.disable is True
        assert cfg.thinking_config.thinking_level == genai_types.ThinkingLevel.LOW
        assert "<client_request>" in call["contents"]


def test_single_model_configuration_remains_compatible_without_self_lockout() -> None:
    """Single-model GEMINI_MODEL config retries transient 429 burst on subsequent requests cleanly."""
    should_429 = True

    async def handler(**_):
        if should_429:
            raise genai_errors.APIError(
                429,
                {"error": {"code": 429, "message": "Burst limit", "status": "RESOURCE_EXHAUSTED"}},
            )
        return SimpleNamespace(text=_valid_payload("Single model ok"))

    fake_client = _make_fake_client(handler)
    extractor = GeminiRequirementExtractor(
        _settings(gemini_model="gemini-3.5-flash", gemini_models=[]),
        client_factory=lambda _: fake_client,
    )

    with pytest.raises(GeminiIntegrationError) as exc_info:
        asyncio.run(extractor.extract("Need an online booking portal."))
    assert exc_info.value.status_code == 429

    should_429 = False
    result = asyncio.run(extractor.extract("Need an online booking portal."))
    assert result.requirements[0].title == "Single model ok"
    assert [c["model"] for c in fake_client.calls] == ["gemini-3.5-flash", "gemini-3.5-flash"]


def test_extract_discards_malformed_optional_conflicts_while_preserving_valid_requirements(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Security Finding 2 & Minor 58: Bad optional conflicts[] entries are dropped safely without 502."""
    secret_client_text = "SECRET_UNIQUE_CLIENT_QUOTE_42 Build an e-commerce store with online payments and COD."
    payload = {
        "requirements": [
            {
                "id": "req-1",
                "title": "E-commerce storefront",
                "description": "Online store for retail sales.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "Build an e-commerce store",
            }
        ],
        "clarification_questions": [
            {
                "id": "q-1",
                "question": "Which shipping zones will you cover?",
                "target_item_id": "req-1",
            }
        ],
        "conflicts": [
            {
                "id": "c-blank-title",
                "title": "",
                "proposed_relationship": "CONTRADICTION",
                "explanation": "Should be discarded rather than triggering 502.",
                "evidence_passages": [],
            },
            "not-a-dict",
            {
                "id": "c-bad-rel",
                "title": "Bad Relationship Enum",
                "proposed_relationship": "BOGUS_REL",
                "explanation": "Invalid enum should be dropped individually.",
                "evidence_passages": [],
            },
            {
                "id": "c-valid",
                "title": "Valid Conflict Entry",
                "involved_requirement_ids": ["req-1"],
                "proposed_relationship": "POSSIBLE_CONFLICT",
                "explanation": "Valid optional conflict stays preserved.",
                "evidence_passages": [
                    {"source_id": "original_request", "quote": "online payments"},
                    {"source_id": "original_request", "quote": "COD"},
                ],
            },
        ],
    }

    async def fake_generate(**_):
        return SimpleNamespace(text=json.dumps(payload))

    fake_client = _make_fake_client(fake_generate)
    extractor = GeminiRequirementExtractor(_settings(), client_factory=lambda _: fake_client)

    with caplog.at_level(logging.WARNING):
        result = asyncio.run(extractor.extract(secret_client_text))

    assert len(fake_client.calls) == 1
    assert len(result.requirements) == 1
    assert result.requirements[0].id == "req-1"
    assert len(result.clarification_questions) == 1
    assert [c.id for c in result.conflicts] == ["c-valid"]
    assert "stage=gemini_optional_conflict_discarded" in caplog.text
    assert "dropped=3" in caplog.text
    assert secret_client_text not in caplog.text
    assert "super-secret-gemini-key" not in caplog.text

    # Non-list conflicts field is also safely dropped without invalidating core requirements
    async def non_list_conflicts(**_):
        return SimpleNamespace(
            text=json.dumps(
                {
                    "requirements": payload["requirements"],
                    "clarification_questions": payload["clarification_questions"],
                    "conflicts": "invalid-primitive",
                }
            )
        )

    non_list_result = asyncio.run(
        GeminiRequirementExtractor(_settings(), client_factory=lambda _: _make_fake_client(non_list_conflicts)).extract(
            secret_client_text
        )
    )
    assert len(non_list_result.requirements) == 1
    assert non_list_result.conflicts == []

    # Invalid core requirement still strictly fails with 502 ai_response_invalid
    async def bad_core_req(**_):
        return SimpleNamespace(
            text=json.dumps(
                {
                    "requirements": [{"title": "Missing status", "description": "desc", "proposed_status": "BOGUS"}],
                    "clarification_questions": [],
                    "conflicts": [payload["conflicts"][3]],
                }
            )
        )

    with pytest.raises(GeminiIntegrationError) as exc_info:
        asyncio.run(
            GeminiRequirementExtractor(_settings(), client_factory=lambda _: _make_fake_client(bad_core_req)).extract(
                secret_client_text
            )
        )
    assert exc_info.value.status_code == 502
    assert exc_info.value.error_code == "ai_response_invalid"


def test_extract_clarification_uses_single_call_wraps_sources_and_drops_bad_conflicts(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """extract_clarification runs in a single call, delimits sources, sanitizes logs, and drops bad conflicts."""
    secret_orig = "CONFIDENTIAL_ORIG: Build store with UPI and Cash on delivery."
    secret_clar = "CONFIDENTIAL_CLAR: Decided not to offer cash on delivery. Customers must pay online only."
    clar_payload = {
        "requirements": [
            {
                "id": "req-pay-online",
                "title": "Online Payments Only",
                "description": "Accept online payments without COD.",
                "proposed_status": "CONFIRMED",
                "source_id": "latest_clarification_response",
                "evidence_quote": "Customers must pay online only.",
                "evidence_passages": [
                    {
                        "source_id": "latest_clarification_response",
                        "quote": "Customers must pay online only.",
                    }
                ],
                "proposed_change_status": "CHANGED",
                "replaces_requirement_id": "req-cod",
            }
        ],
        "question_updates": [
            {
                "previous_question_id": "q-cod",
                "target_item_id": "req-cod",
                "proposed_resolution": "SUPERSEDED",
                "evidence_quote": "Decided not to offer cash on delivery.",
                "explanation": "Client dropped cash on delivery.",
            }
        ],
        "clarification_questions": [],
        "conflicts": [
            {"id": "stub-missing-explanation", "title": "Blank stub", "proposed_relationship": "CONTRADICTION"},
            {
                "id": "conf-cod",
                "title": "COD Removed",
                "involved_requirement_ids": ["req-pay-online"],
                "proposed_relationship": "CONTRADICTION",
                "explanation": "Latest clarification removes baseline COD.",
                "evidence_passages": [
                    {"source_id": "original_request", "quote": "Cash on delivery"},
                    {"source_id": "latest_clarification_response", "quote": "Decided not to offer cash on delivery."},
                ],
            },
        ],
    }

    async def fake_generate(**_):
        return SimpleNamespace(text=json.dumps(clar_payload))

    fake_client = _make_fake_client(fake_generate)
    extractor = GeminiRequirementExtractor(_settings(), client_factory=lambda _: fake_client)

    with caplog.at_level(logging.INFO):
        result = asyncio.run(
            extractor.extract_clarification(
                original_request=secret_orig,
                latest_clarification_response=secret_clar,
                previous_summary="req-cod (CONFIRMED): Cash on delivery\nq-cod: Keep COD?",
                request_id="clar-test-1",
            )
        )

    assert len(fake_client.calls) == 1
    call = fake_client.calls[0]
    assert call["config"].response_schema is ExtractedClarificationPayload
    assert "<original_request>" in call["contents"]
    assert "<previous_analysis_summary>" in call["contents"]
    assert "<latest_clarification_response>" in call["contents"]
    assert len(result.requirements) == 1
    assert result.requirements[0].proposed_change_status == RequirementChangeStatus.CHANGED
    assert result.question_updates[0].proposed_resolution == ClarificationResolutionStatus.SUPERSEDED
    assert len(result.conflicts) == 1
    assert result.conflicts[0].id == "conf-cod"
    assert "CONFIDENTIAL_ORIG" not in caplog.text
    assert "CONFIDENTIAL_CLAR" not in caplog.text
    assert "super-secret-gemini-key" not in caplog.text


def test_extract_clarification_reuses_cooldown_fallback_timeout_and_bad_json() -> None:
    """extract_clarification reuses ModelCooldownRegistry, fallback budget, 504 timeout, and 502 schema mapping."""
    now = 100.0
    cooldowns = ModelCooldownRegistry(clock=lambda: now)
    valid_json = json.dumps(
        {
            "requirements": [],
            "question_updates": [],
            "clarification_questions": [],
            "conflicts": [],
        }
    )

    async def rate_limit_then_ok(model: str, **_):
        if model == "gemini-3.5-flash-lite":
            raise genai_errors.APIError(
                429,
                {"error": {"message": "Quota exceeded", "status": "RESOURCE_EXHAUSTED"}},
                None,
            )
        return SimpleNamespace(text=valid_json)

    models_seen: list[str] = []

    def client_factory(_settings_arg):
        async def handler(**kwargs):
            models_seen.append(kwargs["model"])
            return await rate_limit_then_ok(**kwargs)

        return _make_fake_client(handler)

    settings = _settings(
        gemini_models=["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"],
        gemini_timeout_seconds=10.0,
        gemini_model_cooldown_seconds=60.0,
    )
    extractor = GeminiRequirementExtractor(
        settings,
        client_factory=client_factory,
        max_transient_retries=0,
        cooldown_registry=cooldowns,
    )

    first = asyncio.run(
        extractor.extract_clarification(
            original_request="Build online store.",
            latest_clarification_response="No COD",
            previous_summary="req-1: COD",
        )
    )
    assert isinstance(first, ExtractedClarificationPayload)
    assert models_seen == ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
    assert extractor.last_extraction_info is not None
    assert extractor.last_extraction_info.fallback_used is True
    assert extractor.last_extraction_info.selected_model == "gemini-3.1-flash-lite"

    # Subsequent extract_clarification skips cooled primary model immediately
    models_seen.clear()
    asyncio.run(
        extractor.extract_clarification(
            original_request="Build online store.",
            latest_clarification_response="Use AWS",
            previous_summary="req-1: Hosting",
        )
    )
    assert models_seen == ["gemini-3.1-flash-lite"]

    # Timeout maps cleanly to 504 ai_timeout
    async def raise_timeout(**_):
        raise httpx.ReadTimeout("Timed out")

    timeout_extractor = GeminiRequirementExtractor(
        _settings(gemini_timeout_seconds=2.0),
        client_factory=lambda _: _make_fake_client(raise_timeout),
        max_transient_retries=0,
    )
    with pytest.raises(GeminiIntegrationError) as timeout_exc:
        asyncio.run(
            timeout_extractor.extract_clarification(
                original_request="Build online store.",
                latest_clarification_response="No COD",
                previous_summary="summary",
            )
        )
    assert timeout_exc.value.status_code == 504
    assert timeout_exc.value.error_code == "ai_timeout"

    # Malformed JSON maps cleanly to 502 ai_response_invalid
    async def bad_json(**_):
        return SimpleNamespace(text="{not-json")

    bad_json_extractor = GeminiRequirementExtractor(
        _settings(),
        client_factory=lambda _: _make_fake_client(bad_json),
        max_transient_retries=0,
    )
    with pytest.raises(GeminiIntegrationError) as bad_json_exc:
        asyncio.run(
            bad_json_extractor.extract_clarification(
                original_request="Build online store.",
                latest_clarification_response="No COD",
                previous_summary="summary",
            )
        )
    assert bad_json_exc.value.status_code == 502
    assert bad_json_exc.value.error_code == "ai_response_invalid"
