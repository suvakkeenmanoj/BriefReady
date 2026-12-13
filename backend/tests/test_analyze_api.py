"""Integration tests for POST /api/analyze with mocked Gemini responses."""

from collections.abc import Generator
import json
import logging
from types import SimpleNamespace

from fastapi.testclient import TestClient
from google.genai import errors as genai_errors
import httpx
import pytest

from app.api.analyze import get_gemini_extractor
from app.core.config import Settings, get_settings
from app.main import create_app
from app.schemas import EvidenceStatus, RequirementStatus
from app.services.completeness import COMPLETENESS_DIMENSIONS
from app.services.gemini_client import GeminiRequirementExtractor


def _build_test_client(
    settings: Settings,
    fake_client_factory=None,
) -> Generator[TestClient, None, None]:
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    if fake_client_factory is not None:
        app.dependency_overrides[get_gemini_extractor] = lambda: GeminiRequirementExtractor(
            settings,
            client_factory=fake_client_factory,
        )
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def _make_mock_client(handler):
    class _AsyncModels:
        def __init__(self) -> None:
            self.call_count = 0

        async def generate_content(self, *, model: str, contents: str, config) -> object:
            self.call_count += 1
            return await handler(model=model, contents=contents, config=config)

    async_models = _AsyncModels()
    return SimpleNamespace(aio=SimpleNamespace(models=async_models), models_mock=async_models)


def test_analyze_endpoint_runs_full_pipeline_and_preserves_original_request(
    test_settings: Settings,
) -> None:
    """POST /api/analyze runs single Gemini extraction, deterministic verification, and brief assembly."""
    raw_request = "  We need a Dental Booking Portal.\nKeep it modern and fast.  "
    ai_payload = {
        "requirements": [
            {
                "id": "req-1",
                "title": "Dental booking portal",
                "description": "Web portal for dental appointment scheduling.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "dental booking portal",
            },
            {
                "id": "req-2",
                "title": "Modern aesthetic",
                "description": "Clarify visual style and speed expectations.",
                "proposed_status": "UNCLEAR",
                "evidence_quote": "modern and fast",
            },
            {
                "id": "req-3",
                "title": "Hosting provider",
                "description": "Client has not specified where the portal will be hosted.",
                "proposed_status": "MISSING",
                "evidence_quote": None,
            },
        ],
        "clarification_questions": [
            {
                "id": "q-1",
                "question": "What design references or performance targets do you have in mind?",
                "target_item_id": "req-2",
                "rationale": "'Modern and fast' is subjective.",
            },
            {
                "id": "q-2",
                "question": "Which hosting environment should be used?",
                "target_item_id": "req-3",
            },
        ],
    }
    mock_client = _make_mock_client(
        lambda **_: _async_return(SimpleNamespace(text=json.dumps(ai_payload)))
    )

    for client in _build_test_client(test_settings, lambda _: mock_client):
        response = client.post("/api/analyze", json={"client_request": raw_request})

    assert response.status_code == 200
    assert mock_client.models_mock.call_count == 1
    body = response.json()
    assert body["original_request"] == raw_request
    by_id = {item["id"]: item for item in body["requirements"]}
    assert by_id["req-1"]["status"] == RequirementStatus.CONFIRMED
    assert by_id["req-1"]["evidence_quote"] == "Dental Booking Portal"
    assert by_id["req-1"]["evidence_status"] == EvidenceStatus.VERIFIED
    assert by_id["req-2"]["status"] == RequirementStatus.UNCLEAR
    assert by_id["req-3"]["status"] == RequirementStatus.MISSING
    assert by_id["req-3"]["evidence_quote"] is None

    # Deterministic completeness adds omitted applicable dimensions as MISSING (e.g., budget)
    assert "req-gap-budget" in by_id
    assert by_id["req-gap-budget"]["status"] == RequirementStatus.MISSING
    assert by_id["req-gap-budget"]["evidence_quote"] is None
    assert by_id["req-gap-budget"]["evidence_status"] == EvidenceStatus.NOT_APPLICABLE

    assert len(body["project_brief"]["deliverables"]) == 1
    assert body["project_brief"]["deliverables"][0]["source_requirement_id"] == "req-1"
    assert any("[To be confirmed]" in entry for entry in body["project_brief"]["unresolved_decisions"])


async def _async_return(value):
    return value


def test_analyze_endpoint_downgrades_fabricated_gemini_evidence(test_settings: Settings) -> None:
    """Fabricated AI quotes are deterministically downgraded and excluded from brief/deliverables."""
    raw_request = "Build an online appointment website for our physiotherapy clinic."
    ai_payload = {
        "requirements": [
            {
                "id": "req-1",
                "title": "Appointment website",
                "description": "Online appointment booking site.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "online appointment website",
            },
            {
                "id": "req-2",
                "title": "Stripe integration",
                "description": "Accept credit card payments via Stripe.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "Accept Stripe credit card payments",  # fabricated!
            },
            {
                "id": "req-3",
                "title": "Budget range",
                "description": "Budget was not provided.",
                "proposed_status": "MISSING",
                "evidence_quote": "Budget is $5000",  # fabricated on MISSING!
            },
        ],
        "clarification_questions": [],
    }
    mock_client = _make_mock_client(
        lambda **_: _async_return(SimpleNamespace(text=json.dumps(ai_payload)))
    )

    for client in _build_test_client(test_settings, lambda _: mock_client):
        response = client.post("/api/analyze", json={"client_request": raw_request})

    assert response.status_code == 200
    body = response.json()
    by_id = {item["id"]: item for item in body["requirements"]}

    assert by_id["req-1"]["status"] == RequirementStatus.CONFIRMED
    assert by_id["req-2"]["status"] == RequirementStatus.UNCLEAR
    assert by_id["req-2"]["evidence_status"] == EvidenceStatus.UNSUPPORTED
    assert by_id["req-2"]["evidence_quote"] is None
    assert by_id["req-3"]["status"] == RequirementStatus.MISSING
    assert by_id["req-3"]["evidence_quote"] is None

    assert len(body["project_brief"]["deliverables"]) == 1
    assert body["project_brief"]["deliverables"][0]["source_requirement_id"] == "req-1"
    assert "Stripe integration" not in " ".join(body["project_brief"]["confirmed_scope"])
    assert any(q["target_item_id"] == "req-2" for q in body["clarification_questions"])
    assert len(body["warnings"]) >= 2


@pytest.mark.parametrize(
    ("raw_text", "expected_status", "expected_code"),
    [
        (None, 502, "ai_response_invalid"),
        ("not json", 502, "ai_response_invalid"),
        ('{"requirements": [{"title": "A", "description": "B", "proposed_status": "BAD"}]}', 502, "ai_response_invalid"),
    ],
)
def test_analyze_endpoint_maps_invalid_ai_outputs_to_502(
    test_settings: Settings,
    raw_text: str | None,
    expected_status: int,
    expected_code: str,
) -> None:
    """Empty, malformed JSON, and schema-invalid Gemini payloads return structured 502 errors."""
    mock_client = _make_mock_client(lambda **_: _async_return(SimpleNamespace(text=raw_text)))

    for client in _build_test_client(test_settings, lambda _: mock_client):
        response = client.post(
            "/api/analyze",
            json={"client_request": "Build an online portal for event registrations."},
        )

    assert response.status_code == expected_status
    assert response.json()["error_code"] == expected_code


def test_analyze_endpoint_handles_missing_key_and_model() -> None:
    """Missing API key or model returns 503 ai_not_configured without exposing credentials."""
    no_key_settings = Settings(_env_file=None, gemini_api_key=None, gemini_model="gemini-3.5-flash")
    for client in _build_test_client(no_key_settings):
        resp = client.post("/api/analyze", json={"client_request": "Build a landing page for our app."})
        assert resp.status_code == 503
        assert resp.json()["error_code"] == "ai_not_configured"

    no_model_settings = Settings(_env_file=None, gemini_api_key="secret-key", gemini_model="")
    for client in _build_test_client(no_model_settings):
        resp = client.post("/api/analyze", json={"client_request": "Build a landing page for our app."})
        assert resp.status_code == 503
        assert resp.json()["error_code"] == "ai_not_configured"
        assert "secret-key" not in resp.text


def test_analyze_endpoint_handles_timeout_rate_limit_and_upstream_error_safely(
    test_settings: Settings,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Timeouts, 429 rate limits, and upstream failures return sanitized errors without leaks."""
    sensitive_request = "SECRET_CLIENT_BRIEF_TEXT_999 build a customer support portal"

    async def raise_timeout(**_):
        raise httpx.ReadTimeout("timeout")

    for client in _build_test_client(test_settings, lambda _: _make_mock_client(raise_timeout)):
        resp = client.post("/api/analyze", json={"client_request": sensitive_request})
        assert resp.status_code == 504
        assert resp.json()["error_code"] == "ai_timeout"

    async def raise_429(**_):
        raise genai_errors.APIError(
            429,
            {"error": {"code": 429, "message": "Rate limit", "status": "RESOURCE_EXHAUSTED"}},
        )

    for client in _build_test_client(test_settings, lambda _: _make_mock_client(raise_429)):
        resp = client.post("/api/analyze", json={"client_request": sensitive_request})
        assert resp.status_code == 429
        assert resp.json()["error_code"] == "rate_limited"

    async def raise_upstream(**_):
        raise genai_errors.APIError(
            500,
            {"error": {"code": 500, "message": "Internal provider trace dummy-test-key", "status": "INTERNAL"}},
        )

    with caplog.at_level(logging.DEBUG):
        for client in _build_test_client(test_settings, lambda _: _make_mock_client(raise_upstream)):
            resp = client.post("/api/analyze", json={"client_request": sensitive_request})

    assert resp.status_code == 502
    assert resp.json()["error_code"] == "ai_service_unavailable"
    assert "dummy-test-key" not in resp.text
    assert "Internal provider trace" not in resp.text
    assert "SECRET_CLIENT_BRIEF_TEXT_999" not in resp.text
    assert "dummy-test-key" not in caplog.text
    assert "SECRET_CLIENT_BRIEF_TEXT_999" not in caplog.text


def test_analyze_endpoint_enforces_request_validation_and_configured_limits() -> None:
    """Empty/malformed inputs return 422, configured char limit returns 422, body limit returns 413."""
    strict_settings = Settings(
        _env_file=None,
        allowed_hosts=["testserver", "localhost"],
        min_request_chars=15,
        max_request_chars=120,
        max_body_bytes=1024,
        gemini_api_key="dummy-key",
        gemini_model="gemini-3.5-flash",
    )

    for client in _build_test_client(strict_settings):
        empty_resp = client.post("/api/analyze", json={"client_request": "   "})
        assert empty_resp.status_code == 422
        assert empty_resp.json()["error_code"] == "validation_error"

        malformed_json = client.post(
            "/api/analyze",
            content="{not valid json",
            headers={"Content-Type": "application/json"},
        )
        assert malformed_json.status_code == 422
        assert malformed_json.json()["error_code"] == "validation_error"

        too_long_chars = client.post("/api/analyze", json={"client_request": "a" * 150})
        assert too_long_chars.status_code == 422
        assert too_long_chars.json()["error_code"] == "validation_error"

        too_large_body = client.post("/api/analyze", json={"client_request": "a" * 1200})
        assert too_large_body.status_code == 413
        assert too_large_body.json()["error_code"] == "payload_too_large"


def test_analyze_endpoint_maps_provider_504_to_504_ai_timeout_and_logs_safely(
    test_settings: Settings,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """POST /api/analyze translates Gemini server 504 into HTTP 504 ai_timeout, not 502."""
    sensitive_request = "SECRET_FRONTEND_504_REQUEST_TEXT"

    async def raise_provider_504(**_):
        raise genai_errors.ServerError(
            504,
            {"error": {"code": 504, "message": "Deadline exceeded", "status": "DEADLINE_EXCEEDED"}},
        )

    mock_client = _make_mock_client(raise_provider_504)
    with caplog.at_level(logging.INFO):
        for client in _build_test_client(test_settings, lambda _: mock_client):
            resp = client.post("/api/analyze", json={"client_request": sensitive_request})

    assert resp.status_code == 504
    assert resp.json()["error_code"] == "ai_timeout"
    assert 1 <= mock_client.models_mock.call_count <= 2
    assert "stage=analysis_start" in caplog.text
    assert "stage=gemini_request_failed" in caplog.text
    assert "provider_status=504" in caplog.text
    assert sensitive_request not in caplog.text
    assert sensitive_request not in resp.text


def test_analyze_endpoint_fallback_preserves_verification_completeness_and_synthetic_isolation(
    test_settings: Settings,
) -> None:
    """Fallback responses undergo full evidence verification, 12-dimension checks, and synthetic isolation."""
    raw_request = "  Build an online booking portal for patients.  "
    fallback_payload = {
        "requirements": [
            {
                "id": "req-1",
                "title": "Online booking portal",
                "description": "Allow patients to book online.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "online booking portal",
            },
            {
                "id": "req-2",
                "title": "Mobile app push notifications",
                "description": "Send push alerts to native iOS/Android app.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "Send push alerts on iOS",  # fabricated by fallback model!
            },
        ],
        "clarification_questions": [],
    }
    attempted_models: list[str] = []

    async def primary_429_fallback_ok(model: str, **_):
        attempted_models.append(model)
        if model == "gemini-3.5-flash-lite":
            raise genai_errors.APIError(
                429,
                {"error": {"code": 429, "message": "Quota exceeded", "status": "RESOURCE_EXHAUSTED"}},
            )
        return SimpleNamespace(text=json.dumps(fallback_payload))

    fallback_settings = test_settings.model_copy(
        update={
            "gemini_model": "",
            "gemini_models": ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"],
            "gemini_model_cooldown_seconds": 120.0,
        }
    )
    mock_client = _make_mock_client(primary_429_fallback_ok)

    # Inject via default get_gemini_extractor path (no custom cooldown registry) so state persists across requests
    app = create_app(fallback_settings)
    app.dependency_overrides[get_settings] = lambda: fallback_settings
    app.dependency_overrides[get_gemini_extractor] = lambda: GeminiRequirementExtractor(
        fallback_settings,
        client_factory=lambda _: mock_client,
    )
    with TestClient(app) as client:
        resp1 = client.post("/api/analyze", json={"client_request": raw_request})
        resp2 = client.post("/api/analyze", json={"client_request": raw_request})
    app.dependency_overrides.clear()

    assert resp1.status_code == 200
    assert resp2.status_code == 200
    # Request 1 tried primary (429) then fallback; Request 2 skipped exhausted primary
    assert attempted_models == [
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "gemini-3.1-flash-lite",
    ]

    body = resp1.json()
    assert body["original_request"] == raw_request
    by_id = {item["id"]: item for item in body["requirements"]}

    # Verified item enters confirmed scope/deliverables; fabricated evidence is downgraded
    assert by_id["req-1"]["status"] == RequirementStatus.CONFIRMED
    assert by_id["req-2"]["status"] == RequirementStatus.UNCLEAR
    assert by_id["req-2"]["evidence_status"] == EvidenceStatus.UNSUPPORTED
    assert by_id["req-2"]["evidence_quote"] is None

    # Synthetic gaps stay MISSING with no fabricated quotes and never enter scope or deliverables
    synthetic_gaps = [item for item in body["requirements"] if item["id"].startswith("req-gap-")]
    assert synthetic_gaps
    assert all(item["status"] == RequirementStatus.MISSING for item in synthetic_gaps)
    assert all(item["evidence_quote"] is None for item in synthetic_gaps)
    assert all(item["evidence_status"] == EvidenceStatus.NOT_APPLICABLE for item in synthetic_gaps)

    deliverable_sources = {d["source_requirement_id"] for d in body["project_brief"]["deliverables"]}
    assert deliverable_sources == {"req-1"}
    assert "Mobile app push notifications" not in " ".join(body["project_brief"]["confirmed_scope"])
    for gap in synthetic_gaps:
        assert gap["id"] not in deliverable_sources
        assert gap["title"] not in " ".join(body["project_brief"]["confirmed_scope"])

    # Preserve all 12 completeness dimensions and populate M2 priorities without excluding gaps
    assert len(COMPLETENESS_DIMENSIONS) == 12
    assert len(body["clarification_questions"]) >= len(synthetic_gaps) + 1
    assert all(q["impact_level"] in {"HIGH", "MEDIUM", "LOW"} for q in body["clarification_questions"])
    assert by_id["req-1"]["impact_level"] is None
    assert "req-1" not in {d["related_requirement_id"] for d in body["prioritized_decisions"]}


def test_analyze_endpoint_m1_multi_passage_and_conflict_downgrade_with_single_llm_call(
    test_settings: Settings,
) -> None:
    """POST /api/analyze populates multi-passage offsets, downgrades CONTRADICTION claims, and uses 1 LLM call."""
    raw_request = (
        "Build a storefront with searchable product catalog. "
        "Customers can filter items in the searchable product catalog on mobile too.\n\n"
        "The store must have no online payments.\n\n"
        "On second thought, checkout must accept UPI."
    )
    ai_payload = {
        "requirements": [
            {
                "id": "req-catalog",
                "title": "Product Catalog",
                "description": "Searchable product catalog with mobile filtering.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "searchable product catalog",
                "evidence_quotes": [
                    "filter items in the searchable product catalog on mobile too",
                ],
                "category": "functional_scope",
            },
            {
                "id": "req-no-pay",
                "title": "Exclude Online Payments",
                "description": "Store excludes online payments.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "The store must have no online payments.",
                "category": "payments",
            },
            {
                "id": "req-upi",
                "title": "UPI Checkout",
                "description": "Accept UPI payments at checkout.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "checkout must accept UPI",
                "category": "payments",
            },
        ],
        "clarification_questions": [],
        "conflicts": [
            {
                "id": "conf-pay",
                "title": "No Online Payments vs. Accept UPI",
                "involved_requirement_ids": ["req-no-pay", "req-upi"],
                "proposed_relationship": "CONTRADICTION",
                "explanation": "No online payments contradicts accepting UPI at checkout.",
                "evidence_passages": [
                    {"source_id": "original_request", "quote": "The store must have no online payments."},
                    {"source_id": "original_request", "quote": "checkout must accept UPI"},
                ],
                "clarification_question": "Should online payments like UPI be enabled or excluded?",
            }
        ],
    }
    mock_client = _make_mock_client(
        lambda **_: _async_return(SimpleNamespace(text=json.dumps(ai_payload)))
    )

    for client in _build_test_client(test_settings, lambda _: mock_client):
        response = client.post("/api/analyze", json={"client_request": raw_request})

    assert response.status_code == 200
    assert mock_client.models_mock.call_count == 1
    body = response.json()
    by_id = {item["id"]: item for item in body["requirements"]}

    # Multi-passage verified evidence with exact codepoint offsets
    catalog_evs = by_id["req-catalog"]["evidence_items"]
    assert len(catalog_evs) == 2
    assert all(ev["source_id"] == "original_request" for ev in catalog_evs)
    for ev in catalog_evs:
        assert raw_request[ev["start_offset"] : ev["end_offset"]] == ev["quote"]

    # Contradicted CONFIRMED requirements downgraded to UNCLEAR and excluded from brief/deliverables
    assert by_id["req-no-pay"]["status"] == RequirementStatus.UNCLEAR
    assert by_id["req-upi"]["status"] == RequirementStatus.UNCLEAR
    deliverable_sources = {d["source_requirement_id"] for d in body["project_brief"]["deliverables"]}
    assert deliverable_sources == {"req-catalog"}
    assert "req-no-pay" not in deliverable_sources
    assert "req-upi" not in deliverable_sources

    # Conflict populated with bidirectional linked_question_id <-> linked_conflict_id
    assert len(body["conflicts"]) >= 1
    conflict = next(c for c in body["conflicts"] if c["conflict_id"] == "conf-pay")
    assert conflict["relationship"] == "CONTRADICTION"
    assert conflict["resolution_status"] == "UNRESOLVED"
    q_by_id = {q["id"]: q for q in body["clarification_questions"]}
    assert conflict["linked_question_id"] in q_by_id
    assert q_by_id[conflict["linked_question_id"]]["linked_conflict_id"] == "conf-pay"


def test_analyze_endpoint_conditional_overlap_and_l1_reconciliation_single_call(
    test_settings: Settings,
) -> None:
    """Conditional shipping overlap emits CONDITIONAL_OVERLAP (NEEDS_REVIEW) and L1 prunes covered MISSING items."""
    raw_request = (
        "Build an appliance store accepting UPI and Razorpay. "
        "Total budget is ₹80,000 and launch within 6 weeks. "
        "Shipping is free for premium members. "
        "Shipping costs ₹50 for orders below ₹2,000. "
        "Large appliances have an additional ₹100 handling charge."
    )
    ai_payload = {
        "requirements": [
            {
                "id": "req-store",
                "title": "Appliance Store",
                "description": "Online appliance store.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "appliance store",
                "category": "functional_scope",
            },
            {
                "id": "req-pay",
                "title": "UPI and Razorpay",
                "description": "Accept UPI and Razorpay payments.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "accepting UPI and Razorpay",
                "category": "payments",
            },
            {
                "id": "req-bud",
                "title": "Project Budget",
                "description": "Total budget is ₹80,000.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "Total budget is ₹80,000",
                "category": "budget",
            },
            {
                "id": "req-time",
                "title": "Launch Timeline",
                "description": "Launch within 6 weeks.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "launch within 6 weeks",
                "category": "timeline_constraints",
            },
            {
                "id": "req-false-miss-pay",
                "title": "Payment Gateway",
                "description": "Payment gateway unspecified.",
                "proposed_status": "MISSING",
                "evidence_quote": None,
                "category": "payments",
            },
        ],
        "clarification_questions": [],
        "conflicts": [
            {
                "id": "conf-cond",
                "title": "Shipping & Handling Rules Interaction",
                "involved_requirement_ids": [],
                "proposed_relationship": "CONTRADICTION",  # guardrail must convert to CONDITIONAL_OVERLAP
                "explanation": "Premium free shipping, under-₹2,000 fee, and appliance handling charge overlap.",
                "evidence_passages": [
                    {"source_id": "original_request", "quote": "Shipping is free for premium members."},
                    {"source_id": "original_request", "quote": "Shipping costs ₹50 for orders below ₹2,000."},
                    {"source_id": "original_request", "quote": "Large appliances have an additional ₹100 handling charge."},
                ],
                "clarification_question": "Do premium members pay the ₹100 large appliance handling charge?",
            }
        ],
    }
    mock_client = _make_mock_client(
        lambda **_: _async_return(SimpleNamespace(text=json.dumps(ai_payload)))
    )

    for client in _build_test_client(test_settings, lambda _: mock_client):
        response = client.post("/api/analyze", json={"client_request": raw_request})

    assert response.status_code == 200
    assert mock_client.models_mock.call_count == 1
    body = response.json()
    by_id = {item["id"]: item for item in body["requirements"]}

    # L1 reconciliation pruned false MISSING payment requirement & did not emit budget/payment gaps
    assert "req-false-miss-pay" not in by_id
    assert "req-gap-budget" not in by_id
    assert "req-gap-payments" not in by_id
    assert "req-gap-timeline_constraints" not in by_id

    # Guardrail reclassified candidate CONTRADICTION -> CONDITIONAL_OVERLAP (NEEDS_REVIEW) with question link
    assert len(body["conflicts"]) == 1
    conf = body["conflicts"][0]
    assert conf["relationship"] == "CONDITIONAL_OVERLAP"
    assert conf["resolution_status"] == "NEEDS_REVIEW"
    assert len(conf["evidence_items"]) == 3
    q_by_id = {q["id"]: q for q in body["clarification_questions"]}
    assert conf["linked_question_id"] in q_by_id
    assert q_by_id[conf["linked_question_id"]]["linked_conflict_id"] == conf["conflict_id"]


def test_analyze_endpoint_m2_prioritizes_conflicts_compliance_and_low_preferences_single_call(
    test_settings: Settings,
) -> None:
    """POST /api/analyze ranks unresolved items HIGH/MEDIUM/LOW deterministically in 1 Gemini call."""
    raw_request = (
        "Build a public WCAG accessible clinic portal with online appointment booking and blue button colour. "
        "No online payments allowed. Checkout must accept UPI."
    )
    ai_payload = {
        "requirements": [
            {
                "id": "req-book",
                "title": "Appointment Booking",
                "description": "Online clinic appointment booking.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "online appointment booking",
                "category": "functional_scope",
            },
            {
                "id": "req-wcag",
                "title": "WCAG Accessibility Targets",
                "description": "Clarify WCAG version and screen reader testing targets.",
                "proposed_status": "UNCLEAR",
                "evidence_quote": "public WCAG accessible",
                "category": "design_ux",
            },
            {
                "id": "req-color",
                "title": "Blue button colour aesthetic",
                "description": "Clarify preferred shade of blue button colour.",
                "proposed_status": "UNCLEAR",
                "evidence_quote": "blue button colour",
                "category": "design_ux",
            },
            {
                "id": "req-no-pay",
                "title": "No online payments",
                "description": "Disable online payments.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "No online payments allowed.",
                "category": "payments",
            },
            {
                "id": "req-upi",
                "title": "Accept UPI",
                "description": "Accept UPI at checkout.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "Checkout must accept UPI.",
                "category": "payments",
            },
        ],
        "clarification_questions": [],
        "conflicts": [
            {
                "id": "conf-pay",
                "title": "Online Payments Contradiction",
                "involved_requirement_ids": ["req-no-pay", "req-upi"],
                "proposed_relationship": "CONTRADICTION",
                "explanation": "Disabling online payments contradicts accepting UPI.",
                "evidence_passages": [
                    {"source_id": "original_request", "quote": "No online payments allowed."},
                    {"source_id": "original_request", "quote": "Checkout must accept UPI."},
                ],
                "clarification_question": "Should online UPI checkout be supported or disabled?",
            }
        ],
    }
    mock_client = _make_mock_client(
        lambda **_: _async_return(SimpleNamespace(text=json.dumps(ai_payload)))
    )

    for client in _build_test_client(test_settings, lambda _: mock_client):
        response = client.post("/api/analyze", json={"client_request": raw_request})

    assert response.status_code == 200
    assert mock_client.models_mock.call_count == 1
    body = response.json()

    decisions = body["prioritized_decisions"]
    assert decisions
    assert [d["rank"] for d in decisions] == list(range(1, len(decisions) + 1))

    # Confirmed booking item is never ranked and carries no priority metadata
    by_req = {item["id"]: item for item in body["requirements"]}
    assert by_req["req-book"]["status"] == "CONFIRMED"
    assert by_req["req-book"]["impact_level"] is None
    assert "req-book" not in {d["related_requirement_id"] for d in decisions}

    # Payment contradiction ranks HIGH with bidirectional question link; healthcare security/WCAG rank HIGH; button color LOW
    conf_decision = next(d for d in decisions if d["related_conflict_id"] == "conf-pay")
    assert conf_decision["priority"] == "HIGH"
    assert conf_decision["linked_question_id"] == body["conflicts"][0]["linked_question_id"]

    by_decision_req = {d["related_requirement_id"]: d for d in decisions if d["related_requirement_id"]}
    assert by_decision_req["req-gap-security_privacy"]["priority"] == "HIGH"
    assert by_decision_req["req-wcag"]["priority"] == "HIGH"
    assert by_decision_req["req-gap-infrastructure_hosting"]["priority"] == "MEDIUM"
    assert by_decision_req["req-gap-maintenance_support"]["priority"] == "MEDIUM"
    assert by_decision_req["req-color"]["priority"] == "LOW"


def test_analyze_endpoint_m2_cross_domain_prioritisation_and_completeness(
    test_settings: Settings,
) -> None:
    """Exit gate: POST /api/analyze enforces L2 + I2 + M1 + R2 contracts across distinct project domains."""
    scenarios = [
        {
            "name": "ecommerce",
            "request": (
                "Build an e-commerce store for ceramic mugs. "
                "The storefront should have a modern pastel button colour style."
            ),
            "payload": {
                "requirements": [
                    {
                        "id": "r-store",
                        "title": "Ceramic Mugs Storefront",
                        "description": "Online catalog for ceramic mugs.",
                        "proposed_status": "CONFIRMED",
                        "evidence_quote": "e-commerce store for ceramic mugs",
                        "category": "functional_scope",
                    },
                    {
                        "id": "r-style",
                        "title": "Pastel button colour style",
                        "description": "Clarify visual colour palette for storefront buttons.",
                        "proposed_status": "UNCLEAR",
                        "evidence_quote": "modern pastel button colour style",
                        "category": "design_ux",
                    },
                ],
                "clarification_questions": [],
            },
            "confirmed_id": "r-store",
            "expect_priorities": {
                "req-gap-budget": "HIGH",
                "req-gap-payments": "HIGH",
                "req-gap-timeline_constraints": "HIGH",
                "req-gap-users_roles": "MEDIUM",
                "r-style": "LOW",
            },
            "forbid_gaps": set(),
            "expect_deliverables": {"r-store"},
        },
        {
            "name": "healthcare_booking",
            "request": (
                "Build a clinic patient booking portal for scheduling doctor appointments "
                "with role-based medical record permissions."
            ),
            "payload": {
                "requirements": [
                    {
                        "id": "r-clinic",
                        "title": "Clinic Appointment Portal",
                        "description": "Online scheduling portal for patients and clinic staff.",
                        "proposed_status": "CONFIRMED",
                        "evidence_quote": "clinic patient booking portal for scheduling doctor appointments",
                        "category": "functional_scope",
                    },
                    {
                        "id": "r-rbac",
                        "title": "Granular Medical Record RBAC",
                        "description": "Clarify doctor and patient record permission boundaries.",
                        "proposed_status": "MISSING",
                        "evidence_quote": None,
                        "category": "users_roles",
                    },
                ],
                "clarification_questions": [],
            },
            "confirmed_id": "r-clinic",
            "expect_priorities": {
                "req-gap-security_privacy": "HIGH",
                "r-rbac": "HIGH",
                "req-gap-budget": "HIGH",
            },
            "forbid_gaps": {"req-gap-delivery_fulfillment", "req-gap-payments"},
            "expect_deliverables": {"r-clinic"},
        },
        {
            "name": "accessible_public_portal",
            "request": (
                "Build an informational public education portal that must meet WCAG AA accessibility "
                "standards for screen reader users."
            ),
            "payload": {
                "requirements": [
                    {
                        "id": "r-edu",
                        "title": "Public Education Portal",
                        "description": "Informational public education resource portal.",
                        "proposed_status": "CONFIRMED",
                        "evidence_quote": "informational public education portal",
                        "category": "functional_scope",
                    },
                    {
                        "id": "r-a11y",
                        "title": "WCAG Screen Reader Standards",
                        "description": "Clarify WCAG AA conformance criteria and assistive screen reader flows.",
                        "proposed_status": "UNCLEAR",
                        "evidence_quote": "WCAG AA accessibility standards for screen reader users",
                        "category": "design_ux",
                    },
                ],
                "clarification_questions": [],
            },
            "confirmed_id": "r-edu",
            "expect_priorities": {
                "r-a11y": "HIGH",
                "req-gap-budget": "HIGH",
            },
            "forbid_gaps": {"req-gap-payments", "req-gap-delivery_fulfillment"},
            "expect_deliverables": {"r-edu"},
        },
        {
            "name": "local_cli_library",
            "request": (
                "Build a local Python CLI tool published as a PyPI package for linting OpenAPI files."
            ),
            "payload": {
                "requirements": [
                    {
                        "id": "r-cli",
                        "title": "OpenAPI Linter CLI",
                        "description": "Local Python CLI tool published as a PyPI package.",
                        "proposed_status": "CONFIRMED",
                        "evidence_quote": "local Python CLI tool published as a PyPI package",
                        "category": "functional_scope",
                    }
                ],
                "clarification_questions": [],
            },
            "confirmed_id": "r-cli",
            "expect_priorities": {
                "req-gap-budget": "HIGH",
                "req-gap-timeline_constraints": "HIGH",
            },
            "forbid_gaps": {
                "req-gap-design_ux",
                "req-gap-payments",
                "req-gap-delivery_fulfillment",
                "req-gap-infrastructure_hosting",
                "req-gap-users_roles",
            },
            "expect_deliverables": {"r-cli"},
        },
        {
            "name": "saas_admin_roles",
            "request": (
                "Build a team workflow tracker dashboard with task boards and modern card styling."
            ),
            "payload": {
                "requirements": [
                    {
                        "id": "r-board",
                        "title": "Task Boards Dashboard",
                        "description": "Team task tracking boards.",
                        "proposed_status": "CONFIRMED",
                        "evidence_quote": "team workflow tracker dashboard with task boards",
                        "category": "functional_scope",
                    },
                    {
                        "id": "r-admin",
                        "title": "Administrator Permissions",
                        "description": "Admin and member permission levels are unspecified.",
                        "proposed_status": "MISSING",
                        "evidence_quote": None,
                        "category": "users_roles",
                    },
                    {
                        "id": "r-ui",
                        "title": "Modern card styling",
                        "description": "Clarify visual style for task cards.",
                        "proposed_status": "UNCLEAR",
                        "evidence_quote": "modern card styling",
                        "category": "design_ux",
                    },
                ],
                "clarification_questions": [],
            },
            "confirmed_id": "r-board",
            "expect_priorities": {
                "req-gap-budget": "HIGH",
                "r-admin": "MEDIUM",
                "r-ui": "LOW",
            },
            "forbid_gaps": {"req-gap-payments", "req-gap-delivery_fulfillment"},
            "expect_deliverables": {"r-board"},
        },
        {
            "name": "conflicted_ecommerce",
            "request": (
                "Build an online store with product catalog. Product catalog shows prices clearly. "
                "Shipping is free for all orders. Shipping costs ₹50 below ₹2,000."
            ),
            "payload": {
                "requirements": [
                    {
                        "id": "r-cat",
                        "title": "Product Catalog",
                        "description": "Display store products and prices.",
                        "proposed_status": "CONFIRMED",
                        "evidence_quote": "product catalog",
                        "evidence_quotes": ["Product catalog shows prices clearly"],
                        "category": "functional_scope",
                    },
                    {
                        "id": "r-free",
                        "title": "Free Shipping Rule",
                        "description": "Shipping is free for all orders.",
                        "proposed_status": "CONFIRMED",
                        "evidence_quote": "Shipping is free for all orders.",
                        "category": "delivery_fulfillment",
                    },
                    {
                        "id": "r-fee",
                        "title": "Low-Order Shipping Fee",
                        "description": "Shipping costs ₹50 below ₹2,000.",
                        "proposed_status": "CONFIRMED",
                        "evidence_quote": "Shipping costs ₹50 below ₹2,000.",
                        "category": "delivery_fulfillment",
                    },
                ],
                "clarification_questions": [],
                "conflicts": [
                    {
                        "id": "conf-ship",
                        "title": "Free Shipping vs Under-threshold Fee",
                        "involved_requirement_ids": ["r-free", "r-fee"],
                        "proposed_relationship": "CONTRADICTION",
                        "explanation": "Universal free shipping contradicts charging ₹50 below ₹2,000.",
                        "evidence_passages": [
                            {"source_id": "original_request", "quote": "Shipping is free for all orders."},
                            {"source_id": "original_request", "quote": "Shipping costs ₹50 below ₹2,000."},
                        ],
                        "clarification_question": "Is shipping free for all orders or ₹50 below ₹2,000?",
                    }
                ],
            },
            "confirmed_id": "r-cat",
            "expect_priorities": {
                "req-gap-timeline_constraints": "HIGH",
                "req-gap-payments": "HIGH",
                "req-gap-infrastructure_hosting": "MEDIUM",
                "req-gap-design_ux": "LOW",
            },
            "expect_conflict_id": "conf-ship",
            "forbid_gaps": set(),
            "expect_deliverables": {"r-cat"},
        },
    ]

    for scenario in scenarios:
        mock_client = _make_mock_client(
            lambda payload=scenario["payload"], **_: _async_return(
                SimpleNamespace(text=json.dumps(payload))
            )
        )
        for client in _build_test_client(test_settings, lambda _, mc=mock_client: mc):
            response = client.post("/api/analyze", json={"client_request": scenario["request"]})

        assert response.status_code == 200, scenario["name"]
        assert mock_client.models_mock.call_count == 1, scenario["name"]
        body = response.json()

        # Verify M3 absence and M2 schema invariants matching frontend api.ts guards
        assert "change_history" not in body, scenario["name"]
        by_req = {item["id"]: item for item in body["requirements"]}
        assert by_req[scenario["confirmed_id"]]["status"] == "CONFIRMED", scenario["name"]
        assert by_req[scenario["confirmed_id"]]["impact_level"] is None, scenario["name"]
        assert by_req[scenario["confirmed_id"]]["impact_reason"] is None, scenario["name"]
        assert by_req[scenario["confirmed_id"]]["risk_if_unresolved"] is None, scenario["name"]

        for forbidden_gap in scenario["forbid_gaps"]:
            assert forbidden_gap not in by_req, f"{scenario['name']} emitted {forbidden_gap}"

        decisions = body["prioritized_decisions"]
        assert [d["rank"] for d in decisions] == list(range(1, len(decisions) + 1)), scenario["name"]
        assert scenario["confirmed_id"] not in {
            d["related_requirement_id"] for d in decisions
        }, scenario["name"]
        for d in decisions:
            fs = d["factor_scores"]
            assert fs["total_score"] == (
                fs["scope"] + fs["budget_cost"] + fs["timeline"] + fs["architecture"] + fs["operational_risk"]
            )
            assert all(0 <= fs[k] <= 3 for k in ("scope", "budget_cost", "timeline", "architecture", "operational_risk"))
            assert d["reason"].strip()
            assert d["risk_if_unresolved"].strip()

        by_decision_req = {
            d["related_requirement_id"]: d for d in decisions if d["related_requirement_id"]
        }
        for req_id, expected_level in scenario["expect_priorities"].items():
            assert req_id in by_decision_req, f"{scenario['name']} missing {req_id} in decisions"
            assert by_decision_req[req_id]["priority"] == expected_level, (
                f"{scenario['name']} {req_id} expected {expected_level}"
            )

        assert {
            d["source_requirement_id"] for d in body["project_brief"]["deliverables"]
        } == scenario["expect_deliverables"], scenario["name"]

        if "expect_conflict_id" in scenario:
            conf_id = scenario["expect_conflict_id"]
            conf_decision = next(
                d for d in decisions if d["related_conflict_id"] == conf_id
            )
            assert conf_decision["priority"] == "HIGH"
            assert conf_decision["linked_question_id"] == body["conflicts"][0]["linked_question_id"]
            assert len(by_req[scenario["confirmed_id"]]["evidence_items"]) == 2


def test_analyze_endpoint_chocolate_compound_requirement_splits_safely_single_call(
    test_settings: Settings,
) -> None:
    """Client A Chocolate compound CONFIRMED design candidate decomposes into responsive CONFIRMED + 3 UNCLEAR subfacets."""
    raw_request = (
        "Build an online store for Client A Chocolates. "
        "The website should work properly on mobile phones and desktops. "
        "We want a simple, attractive design that reflects our chocolate brand."
    )
    payload = {
        "requirements": [
            {
                "id": "r-store",
                "title": "Chocolate online storefront",
                "description": "Build an online store for Client A Chocolates.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "online store for Client A Chocolates",
                "category": "functional_scope",
            },
            {
                "id": "r-brand-design",
                "title": "Responsive Design and Brand Aesthetic",
                "description": "Mobile/desktop responsive design that is simple, attractive, and reflects our chocolate brand.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": (
                    "The website should work properly on mobile phones and desktops. "
                    "We want a simple, attractive design that reflects our chocolate brand."
                ),
                "category": "design_ux",
            },
        ],
        "clarification_questions": [],
    }
    mock_client = _make_mock_client(
        lambda **_: _async_return(SimpleNamespace(text=json.dumps(payload)))
    )
    for client in _build_test_client(test_settings, lambda _: mock_client):
        response = client.post("/api/analyze", json={"client_request": raw_request})

    assert response.status_code == 200
    assert mock_client.models_mock.call_count == 1
    body = response.json()
    assert body["original_request"] == raw_request

    subfacets = [
        req for req in body["requirements"] if req.get("parent_requirement_id") == "r-brand-design"
    ]
    by_subfacet = {req["subfacet_key"]: req for req in subfacets}
    assert set(by_subfacet.keys()) == {
        "responsive_support",
        "design_simplicity",
        "visual_aesthetic",
        "brand_guidelines",
    }

    assert by_subfacet["responsive_support"]["status"] == "CONFIRMED"
    assert by_subfacet["design_simplicity"]["status"] == "UNCLEAR"
    assert by_subfacet["visual_aesthetic"]["status"] == "UNCLEAR"
    assert by_subfacet["brand_guidelines"]["status"] == "UNCLEAR"

    for sub in subfacets:
        ev = sub["evidence_items"][0]
        assert ev["verification_status"] == "VERIFIED"
        assert raw_request[ev["start_offset"] : ev["end_offset"]] == ev["quote"]

    deliverable_sources = {d["source_requirement_id"] for d in body["project_brief"]["deliverables"]}
    assert by_subfacet["responsive_support"]["id"] in deliverable_sources
    for unclear_key in ("design_simplicity", "visual_aesthetic", "brand_guidelines"):
        assert by_subfacet[unclear_key]["id"] not in deliverable_sources


def test_analyze_endpoint_chocolate_and_developer_gap_routing_single_call(
    test_settings: Settings,
) -> None:
    """Wave 2 E2E: /api/analyze suppresses developer-owned questions & jargon while preserving completeness & brief notes."""
    raw_request = (
        "Build an online store for Client A Chocolates. "
        "The website should work properly on mobile phones and desktops. "
        "We want a simple, attractive design that reflects our chocolate brand."
    )
    payload = {
        "requirements": [
            {
                "id": "r-store",
                "title": "Chocolate online storefront",
                "description": "Build an online store for Client A Chocolates.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "online store for Client A Chocolates",
                "category": "functional_scope",
            },
            {
                "id": "r-brand-design",
                "title": "Responsive Design and Brand Aesthetic",
                "description": "Responsive site with simple attractive chocolate brand aesthetic.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": (
                    "The website should work properly on mobile phones and desktops. "
                    "We want a simple, attractive design that reflects our chocolate brand."
                ),
                "category": "design_ux",
            },
            {
                "id": "r-lang",
                "title": "Backend Programming Language",
                "description": "Programming language selection for backend service.",
                "proposed_status": "MISSING",
                "evidence_quote": None,
            },
            {
                "id": "r-db",
                "title": "Database Selection",
                "description": "Choose database technology and schema architecture.",
                "proposed_status": "MISSING",
                "evidence_quote": None,
            },
            {
                "id": "r-admin",
                "title": "Admin Dashboard Permissions",
                "description": "Clarify who should be allowed to manage orders and products.",
                "proposed_status": "MISSING",
                "evidence_quote": None,
                "category": "users_roles",
            },
        ],
        "clarification_questions": [
            {
                "id": "q-lang",
                "question": "Which backend programming language should we write the server in?",
                "target_item_id": "r-lang",
            },
            {
                "id": "q-auth-jargon",
                "question": "Which authentication protocol and authorization mechanism should be implemented?",
                "target_item_id": "r-admin",
            },
        ],
    }
    mock_client = _make_mock_client(
        lambda **_: _async_return(SimpleNamespace(text=json.dumps(payload)))
    )
    for client in _build_test_client(test_settings, lambda _: mock_client):
        response = client.post("/api/analyze", json={"client_request": raw_request})

    assert response.status_code == 200
    assert mock_client.models_mock.call_count == 1
    body = response.json()

    by_req = {r["id"]: r for r in body["requirements"]}
    assert by_req["r-lang"]["status"] == "MISSING"
    assert by_req["r-lang"]["decision_owner"] == "DEVELOPER"
    assert by_req["r-db"]["status"] == "MISSING"
    assert by_req["r-db"]["decision_owner"] == "DEVELOPER"

    q_by_target = {q["target_item_id"]: q["question"] for q in body["clarification_questions"]}
    assert "r-lang" not in q_by_target
    assert "r-db" not in q_by_target
    assert "r-admin" in q_by_target
    assert "authentication protocol" not in q_by_target["r-admin"].lower()

    assert "## Developer Implementation Notes" in body["project_brief"]["rendered_markdown"]
    assert "Backend Programming Language" in body["project_brief"]["rendered_markdown"]
    assert "Database Selection" in body["project_brief"]["rendered_markdown"]
