"""Integration tests for POST /api/clarify and POST /api/reclassify."""

from collections.abc import Generator
import json
from types import SimpleNamespace

from fastapi.testclient import TestClient
from google.genai import errors as genai_errors
import httpx
import pytest

from app.api.analyze import get_gemini_extractor
from app.core.config import Settings, get_settings
from app.main import create_app
from app.schemas import (
    AnalysisResponse,
    ClarificationResolutionStatus,
    ConflictItem,
    ConflictRelationship,
    ConflictResolutionStatus,
    EvidenceItem,
    EvidenceSourceId,
    EvidenceStatus,
    RequirementItem,
    RequirementStatus,
)
from app.services.gemini_client import GeminiRequirementExtractor


def _build_client(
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


def _mock_client(handler):
    class _AsyncModels:
        def __init__(self) -> None:
            self.call_count = 0

        async def generate_content(self, *, model: str, contents: str, config) -> object:
            self.call_count += 1
            return await handler(model=model, contents=contents, config=config)

    async_models = _AsyncModels()
    return SimpleNamespace(aio=SimpleNamespace(models=async_models), models_mock=async_models)


def _seed_baseline_response(client: TestClient) -> AnalysisResponse:
    orig = (
        "Build an e-commerce website. Support online payments and cash on delivery. "
        "Delivery within 5 days."
    )
    resp = client.post("/api/analyze", json={"client_request": orig})
    assert resp.status_code == 200
    return AnalysisResponse.model_validate(resp.json())


def test_clarify_endpoint_reconciles_single_call_and_accepts_concise_reply() -> None:
    """POST /api/clarify runs once with single LLM call, reconciles concise reply 'No COD', and updates brief."""
    settings = Settings(
        _env_file=None,
        gemini_api_key="super-secret-clarify-key",
        gemini_model="gemini-3.5-flash",
    )
    orig = (
        "Build an e-commerce website. Support online payments and cash on delivery. "
        "Delivery within 5 days."
    )
    analyze_payload = {
        "requirements": [
            {
                "id": "req-online",
                "title": "Online Payments",
                "description": "Support online checkout.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "online payments",
                "category": "payments",
            },
            {
                "id": "req-cod",
                "title": "Cash on Delivery",
                "description": "Support cash on delivery.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "cash on delivery",
                "category": "payments",
            },
            {
                "id": "req-deliv",
                "title": "5-Day Delivery",
                "description": "Complete delivery within 5 days.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "Delivery within 5 days",
                "category": "delivery_fulfillment",
            },
        ],
        "clarification_questions": [],
    }
    clarify_payload = {
        "requirements": [
            {
                "id": "req-cod",
                "replaces_requirement_id": "req-cod",
                "title": "Cash on Delivery Removed",
                "description": "No COD allowed.",
                "proposed_status": "CONFIRMED",
                "source_id": "latest_clarification_response",
                "evidence_quote": "No COD",
                "proposed_change_status": "SUPERSEDED",
                "category": "payments",
            }
        ],
        "question_updates": [],
        "clarification_questions": [],
        "conflicts": [],
    }
    responses = [analyze_payload, clarify_payload]
    mock = _mock_client(lambda **_: _async_json(responses.pop(0)))

    for client in _build_client(settings, lambda _: mock):
        baseline = _seed_baseline_response(client)
        assert mock.models_mock.call_count == 1

        resp = client.post(
            "/api/clarify",
            json={
                "original_request": orig,
                "latest_clarification_response": "No COD",
                "previous_analysis": baseline.model_dump(),
            },
        )
        assert resp.status_code == 200
        assert mock.models_mock.call_count == 2  # +1 single LLM call on /api/clarify

        updated = AnalysisResponse.model_validate(resp.json())
        assert updated.original_request == orig
        assert updated.latest_clarification_response == "No COD"
        assert updated.clarification_summary is not None
        assert updated.clarification_summary.superseded_requirements
        assert not any("Cash on Delivery" in d.title for d in updated.project_brief.deliverables)
        assert any("Online Payments" in d.title for d in updated.project_brief.deliverables)
        assert any(
            c.resolution_status == ConflictResolutionStatus.RESOLVED
            and any(ev.source_id == EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE for ev in c.evidence_items)
            for c in updated.conflicts
        )


async def _async_json(payload: dict) -> object:
    return SimpleNamespace(text=json.dumps(payload))


def test_clarify_endpoint_enforces_route_scoped_body_limit_and_validation() -> None:
    """/api/clarify enforces max_clarify_body_bytes independently from /api/analyze and rejects bad inputs."""
    settings = Settings(
        _env_file=None,
        gemini_api_key="dummy-key",
        gemini_model="gemini-3.5-flash",
        max_body_bytes=1024,
        max_clarify_body_bytes=32768,
    )
    minimal_analysis = AnalysisResponse(
        original_request="Build an online shop with Stripe payments.",
        requirements=[
            RequirementItem(
                id="req-1",
                title="Stripe Payments",
                description="Support Stripe.",
                status=RequirementStatus.CONFIRMED,
                evidence_quote="Stripe payments",
                evidence_status=EvidenceStatus.VERIFIED,
                evidence_items=[
                    EvidenceItem(
                        source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                        quote="Stripe payments",
                        start_offset=25,
                        end_offset=40,
                        verification_status=EvidenceStatus.VERIFIED,
                    )
                ],
            )
        ],
        project_brief={
            "summary": "Summary",
            "confirmed_scope": ["Stripe Payments: Support Stripe."],
            "unresolved_decisions": [],
            "deliverables": [],
            "rendered_markdown": "# Brief",
        },
    )

    mock = _mock_client(
        lambda **_: _async_json(
            {"requirements": [], "question_updates": [], "clarification_questions": [], "conflicts": []}
        )
    )
    for client in _build_client(settings, lambda _: mock):
        # /api/analyze keeps 1024 byte limit -> 413 on 1500B request
        over_analyze = client.post(
            "/api/analyze",
            json={"client_request": "Build site " + ("x" * 1400)},
        )
        assert over_analyze.status_code == 413

        # /api/clarify succeeds cleanly under max_clarify_body_bytes (32 KB) even when > 1024 bytes
        ok_clar = client.post(
            "/api/clarify",
            json={
                "original_request": minimal_analysis.original_request,
                "latest_clarification_response": "Use Stripe in USD only.",
                "previous_analysis": minimal_analysis.model_dump(),
            },
        )
        assert ok_clar.status_code == 200

        # /api/clarify rejects invalid blank / 1-char / mismatched baseline / history injection -> 422
        bad_blank = client.post(
            "/api/clarify",
            json={
                "original_request": minimal_analysis.original_request,
                "latest_clarification_response": "?",
                "previous_analysis": minimal_analysis.model_dump(),
            },
        )
        assert bad_blank.status_code == 422

        bad_mismatch = client.post(
            "/api/clarify",
            json={
                "original_request": "Completely different initial client request.",
                "latest_clarification_response": "Use AWS",
                "previous_analysis": minimal_analysis.model_dump(),
            },
        )
        assert bad_mismatch.status_code == 422

        bad_history = client.post(
            "/api/clarify",
            json={
                "original_request": minimal_analysis.original_request,
                "latest_clarification_response": "Use AWS",
                "previous_analysis": minimal_analysis.model_dump(),
                "conversation_history": [{"role": "user", "text": "Use AWS"}],
            },
        )
        assert bad_history.status_code == 422

    # Tiny clarify limit -> 413 payload_too_large
    tiny_settings = Settings(
        _env_file=None,
        gemini_api_key="dummy-key",
        gemini_model="gemini-3.5-flash",
        max_clarify_body_bytes=1024,
    )
    for tiny_client in _build_client(tiny_settings, lambda _: mock):
        over_clar = tiny_client.post(
            "/api/clarify",
            json={
                "original_request": minimal_analysis.original_request,
                "latest_clarification_response": "Use AWS " + ("z" * 1200),
                "previous_analysis": minimal_analysis.model_dump(),
            },
        )
        assert over_clar.status_code == 413
        assert over_clar.json()["error_code"] == "payload_too_large"


@pytest.mark.parametrize(
    ("exc_factory", "expected_status", "expected_code"),
    [
        (
            lambda: genai_errors.APIError(
                429,
                {"error": {"message": "Quota exceeded", "status": "RESOURCE_EXHAUSTED"}},
            ),
            429,
            "rate_limited",
        ),
        (lambda: httpx.ReadTimeout("timed out"), 504, "ai_timeout"),
    ],
)
def test_clarify_endpoint_maps_gemini_429_502_503_504_safely(
    exc_factory,
    expected_status: int,
    expected_code: str,
) -> None:
    """POST /api/clarify maps 429/502/503/504 errors cleanly without exposing API credentials."""
    settings = Settings(
        _env_file=None,
        gemini_api_key="super-secret-clarify-key",
        gemini_model="gemini-3.5-flash",
    )
    baseline = AnalysisResponse(
        original_request="Build an appointment booking app.",
        requirements=[],
        project_brief={
            "summary": "Summary",
            "confirmed_scope": [],
            "unresolved_decisions": [],
            "deliverables": [],
            "rendered_markdown": "# Brief",
        },
    )

    async def fail_handler(**_):
        raise exc_factory()

    mock = _mock_client(fail_handler)
    for client in _build_client(settings, lambda _: mock):
        resp = client.post(
            "/api/clarify",
            json={
                "original_request": baseline.original_request,
                "latest_clarification_response": "Deploy on AWS.",
                "previous_analysis": baseline.model_dump(),
            },
        )
        assert resp.status_code == expected_status
        body = resp.json()
        assert body["error_code"] == expected_code
        assert "super-secret-clarify-key" not in json.dumps(body)

    # Bad JSON -> 502 ai_response_invalid
    bad_mock = _mock_client(lambda **_: _async_json_raw("{not valid json"))
    for client in _build_client(settings, lambda _: bad_mock):
        bad_resp = client.post(
            "/api/clarify",
            json={
                "original_request": baseline.original_request,
                "latest_clarification_response": "Deploy on AWS.",
                "previous_analysis": baseline.model_dump(),
            },
        )
        assert bad_resp.status_code == 502
        assert bad_resp.json()["error_code"] == "ai_response_invalid"

    # Missing Gemini API key -> 503 ai_not_configured
    no_key_settings = Settings(_env_file=None, gemini_api_key=None, gemini_model="gemini-3.5-flash")
    for no_key_client in _build_client(no_key_settings):
        no_key_resp = no_key_client.post(
            "/api/clarify",
            json={
                "original_request": baseline.original_request,
                "latest_clarification_response": "Deploy on AWS.",
                "previous_analysis": baseline.model_dump(),
            },
        )
        assert no_key_resp.status_code == 503
        assert no_key_resp.json()["error_code"] == "ai_not_configured"


async def _async_json_raw(text: str) -> object:
    return SimpleNamespace(text=text)


def test_reclassify_endpoint_synchronizes_all_transitions_and_blocks_invalid_promotions() -> None:
    """POST /api/reclassify handles 404/422 errors and synchronizes deliverables, conflicts, questions, and priorities."""
    settings = Settings(_env_file=None, gemini_api_key="dummy-key", gemini_model="gemini-3.5-flash")
    orig = "Build an e-commerce store with product wishlist and fast modern UI. Budget is unknown."
    snapshot = AnalysisResponse(
        original_request=orig,
        requirements=[
            RequirementItem(
                id="req-wish",
                title="Product Wishlist",
                description="Users can save products to a wishlist.",
                status=RequirementStatus.UNCLEAR,
                evidence_quote="product wishlist",
                evidence_status=EvidenceStatus.VERIFIED,
                evidence_items=[
                    EvidenceItem(
                        source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                        quote="product wishlist",
                        start_offset=34,
                        end_offset=50,
                        verification_status=EvidenceStatus.VERIFIED,
                    )
                ],
                evidence_note="Downgraded from conflict review.",
            ),
            RequirementItem(
                id="req-ui",
                title="Fast Modern UI",
                description="Clarify subjective UI expectations.",
                status=RequirementStatus.UNCLEAR,
                evidence_quote="fast modern UI",
                evidence_status=EvidenceStatus.VERIFIED,
                evidence_items=[
                    EvidenceItem(
                        source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                        quote="fast modern UI",
                        start_offset=55,
                        end_offset=69,
                        verification_status=EvidenceStatus.VERIFIED,
                    )
                ],
            ),
            RequirementItem(
                id="req-budget",
                title="Total Project Budget",
                description="Client budget is missing.",
                status=RequirementStatus.MISSING,
            ),
        ],
        conflicts=[
            ConflictItem(
                conflict_id="conf-wish",
                title="Wishlist Scope Ambiguity",
                involved_requirement_ids=["req-wish"],
                relationship=ConflictRelationship.POSSIBLE_CONFLICT,
                explanation="Clarify wishlist rules.",
                evidence_items=[
                    EvidenceItem(
                        source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                        quote="product wishlist",
                        start_offset=34,
                        end_offset=50,
                        verification_status=EvidenceStatus.VERIFIED,
                    ),
                    EvidenceItem(
                        source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                        quote="fast modern UI",
                        start_offset=55,
                        end_offset=69,
                        verification_status=EvidenceStatus.VERIFIED,
                    ),
                ],
                resolution_status=ConflictResolutionStatus.NEEDS_REVIEW,
                linked_question_id="q-wish",
            )
        ],
        clarification_questions=[
            {
                "id": "q-wish",
                "question": "Should wishlist require login?",
                "target_item_id": "req-wish",
                "target_status": "UNCLEAR",
                "linked_conflict_id": "conf-wish",
            },
            {
                "id": "q-ui",
                "question": "What visual references define modern UI?",
                "target_item_id": "req-ui",
                "target_status": "UNCLEAR",
            },
            {
                "id": "q-budget",
                "question": "What is your budget range?",
                "target_item_id": "req-budget",
                "target_status": "MISSING",
            },
        ],
        project_brief={
            "summary": "Summary",
            "confirmed_scope": [],
            "unresolved_decisions": ["Product Wishlist — [To be confirmed]: Clarify."],
            "deliverables": [],
            "rendered_markdown": "# Brief",
        },
    )

    for client in _build_client(settings):
        # 404 when requirement_id absent
        not_found = client.post(
            "/api/reclassify",
            json={
                "original_request": orig,
                "current_analysis": snapshot.model_dump(),
                "requirement_id": "req-nonexistent",
                "target_status": "CONFIRMED",
            },
        )
        assert not_found.status_code == 404

        # 422 when promoting MISSING item with no supporting evidence to CONFIRMED
        unsupported_promo = client.post(
            "/api/reclassify",
            json={
                "original_request": orig,
                "current_analysis": snapshot.model_dump(),
                "requirement_id": "req-budget",
                "target_status": "CONFIRMED",
            },
        )
        assert unsupported_promo.status_code == 422

        # 200 UNCLEAR -> CONFIRMED for verified req-wish adds deliverable and removes CONFIRMED question target
        to_confirmed = client.post(
            "/api/reclassify",
            json={
                "original_request": orig,
                "current_analysis": snapshot.model_dump(),
                "requirement_id": "req-wish",
                "target_status": "CONFIRMED",
            },
        )
        assert to_confirmed.status_code == 200
        confirmed_snap = AnalysisResponse.model_validate(to_confirmed.json())
        assert "req-wish" in {d.source_requirement_id for d in confirmed_snap.project_brief.deliverables}
        assert "req-wish" not in {q.target_item_id for q in confirmed_snap.clarification_questions}
        assert "req-wish" not in {
            d.related_requirement_id for d in confirmed_snap.prioritized_decisions if d.related_requirement_id
        }

        # 200 CONFIRMED -> UNCLEAR removes deliverable and restores clarification question + priority
        back_to_unclear = client.post(
            "/api/reclassify",
            json={
                "original_request": orig,
                "current_analysis": confirmed_snap.model_dump(),
                "requirement_id": "req-wish",
                "target_status": "UNCLEAR",
            },
        )
        assert back_to_unclear.status_code == 200
        unclear_snap = AnalysisResponse.model_validate(back_to_unclear.json())
        assert "req-wish" not in {d.source_requirement_id for d in unclear_snap.project_brief.deliverables}

        # 200 UNCLEAR -> MISSING strips req-wish from conflicts[*].involved_requirement_ids cleanly
        to_missing = client.post(
            "/api/reclassify",
            json={
                "original_request": orig,
                "current_analysis": snapshot.model_dump(),
                "requirement_id": "req-wish",
                "target_status": "MISSING",
            },
        )
        assert to_missing.status_code == 200
        missing_snap = AnalysisResponse.model_validate(to_missing.json())
        wish_item = next(r for r in missing_snap.requirements if r.id == "req-wish")
        assert wish_item.status == RequirementStatus.MISSING
        assert wish_item.evidence_items == []
        assert all("req-wish" not in c.involved_requirement_ids for c in missing_snap.conflicts)


def test_clarify_and_reclassify_preserve_ownership_subfacets_and_reevaluate_constraints(
    test_settings: Settings,
) -> None:
    """Wave 2: Multi-turn clarify and /api/reclassify preserve subfacet traceability while re-evaluating explicit client constraints."""
    orig = (
        "Build a storefront for Client A Chocolates. "
        "The website should work properly on mobile phones and desktops. "
        "We want a simple, attractive design that reflects our chocolate brand."
    )
    initial_payload = {
        "requirements": [
            {
                "id": "r-design",
                "title": "Responsive Design and Brand Aesthetic",
                "description": "Responsive design and brand aesthetic.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": (
                    "The website should work properly on mobile phones and desktops. "
                    "We want a simple, attractive design that reflects our chocolate brand."
                ),
                "category": "design_ux",
            },
            {
                "id": "r-db",
                "title": "Database Selection",
                "description": "Choose relational database engine and schema structure.",
                "proposed_status": "MISSING",
                "evidence_quote": None,
            },
        ],
        "clarification_questions": [],
    }
    clar_text = "We must use PostgreSQL 16 for order data."
    clar_payload = {
        "requirements": [
            {
                "id": "r-db",
                "title": "PostgreSQL 16 Requirement",
                "description": "Store order data in PostgreSQL 16.",
                "proposed_status": "UNCLEAR",
                "source_id": "latest_clarification_response",
                "evidence_quote": "must use PostgreSQL 16 for order data",
                "proposed_change_status": "CHANGED",
            }
        ],
        "question_updates": [],
        "clarification_questions": [],
        "conflicts": [],
    }

    responses = [
        SimpleNamespace(text=json.dumps(initial_payload)),
        SimpleNamespace(text=json.dumps(clar_payload)),
    ]
    call_idx = 0

    async def create_response(**_):
        nonlocal call_idx
        resp = responses[call_idx]
        call_idx += 1
        return resp

    mock_client = _mock_client(create_response)
    for client in _build_client(test_settings, lambda _: mock_client):
        s1_resp = client.post("/api/analyze", json={"client_request": orig})
        assert s1_resp.status_code == 200
        s1 = AnalysisResponse.model_validate(s1_resp.json())

        s1_by_sub = {r.subfacet_key: r for r in s1.requirements if r.subfacet_key}
        brand_item = s1_by_sub["brand_guidelines"]
        assert brand_item.parent_requirement_id == "r-design"
        assert brand_item.decision_owner == "CLIENT"

        s1_by_id = {r.id: r for r in s1.requirements}
        assert s1_by_id["r-db"].decision_owner == "DEVELOPER"
        assert "r-db" not in {q.target_item_id for q in s1.clarification_questions}

        # Reclassify responsive_support CONFIRMED -> UNCLEAR and ensure parent/subfacet/owner persist cleanly
        resp_item = s1_by_sub["responsive_support"]
        reclass_resp = client.post(
            "/api/reclassify",
            json={
                "original_request": orig,
                "current_analysis": s1.model_dump(),
                "requirement_id": resp_item.id,
                "target_status": "UNCLEAR",
            },
        )
        assert reclass_resp.status_code == 200
        reclassified = AnalysisResponse.model_validate(reclass_resp.json())
        reclass_resp_item = next(r for r in reclassified.requirements if r.id == resp_item.id)
        assert reclass_resp_item.parent_requirement_id == "r-design"
        assert reclass_resp_item.subfacet_key == "responsive_support"
        assert reclass_resp_item.decision_owner == "CLIENT"

        # Clarify adds explicit PostgreSQL constraint -> r-db ownership updates from DEVELOPER to CLIENT
        s2_resp = client.post(
            "/api/clarify",
            json={
                "original_request": orig,
                "latest_clarification_response": clar_text,
                "previous_analysis": reclassified.model_dump(),
            },
        )
        assert s2_resp.status_code == 200
        s2 = AnalysisResponse.model_validate(s2_resp.json())
        s2_by_id = {r.id: r for r in s2.requirements}
        assert s2_by_id["r-db"].decision_owner == "CLIENT"
        assert s2_by_id[brand_item.id].parent_requirement_id == "r-design"
        assert s2_by_id[brand_item.id].subfacet_key == "brand_guidelines"


def test_madeline_chocolates_clarify_removes_answered_integration_questions_and_updates_project_brief(
    test_settings: Settings,
) -> None:
    """Clarifying email/SMS/accounting/future-shipping resolves integrations and keeps Client Clarification Questions in sync."""
    orig = "Build an e-commerce store for Madeline Chocolates to sell artisan truffles online."
    s1_payload = {
        "requirements": [
            {
                "id": "r-store",
                "title": "Artisan Chocolate Storefront",
                "description": "Online store for Madeline Chocolates.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "e-commerce store for Madeline Chocolates to sell artisan truffles online.",
                "category": "functional_scope",
            },
            {
                "id": "r-dev-cache",
                "title": "Caching Layer Architecture",
                "description": "Select internal caching strategy and session store.",
                "proposed_status": "MISSING",
                "evidence_quote": None,
            },
        ],
        "clarification_questions": [],
    }
    clar_text = (
        "Order confirmation emails are required at launch. "
        "SMS notifications are not required. "
        "Accounting software integration is not required. "
        "Shipping-provider integration is deferred to a future phase. "
        "Total budget is $8,000 and target launch is in 6 weeks."
    )
    s2_payload = {
        "requirements": [
            {
                "id": "r-email",
                "title": "Order Confirmation Emails",
                "description": "Send customer order confirmation emails at launch.",
                "proposed_status": "CONFIRMED",
                "source_id": "latest_clarification_response",
                "evidence_quote": "Order confirmation emails are required at launch.",
                "category": "integrations",
                "proposed_change_status": "NEW",
            },
            {
                "id": "r-ship-future",
                "title": "Shipping-provider integration",
                "description": "Automated shipping carrier integration planned for Phase 2.",
                "proposed_status": "CONFIRMED",
                "source_id": "latest_clarification_response",
                "evidence_quote": "Shipping-provider integration is deferred to a future phase.",
                "category": "integrations",
                "proposed_change_status": "NEW",
            },
            {
                "id": "r-budget",
                "title": "Project Budget",
                "description": "Total project budget is $8,000.",
                "proposed_status": "CONFIRMED",
                "source_id": "latest_clarification_response",
                "evidence_quote": "Total budget is $8,000",
                "category": "budget",
                "proposed_change_status": "NEW",
            },
            {
                "id": "r-timeline",
                "title": "Launch Timeline",
                "description": "Target launch in 6 weeks.",
                "proposed_status": "CONFIRMED",
                "source_id": "latest_clarification_response",
                "evidence_quote": "target launch is in 6 weeks.",
                "category": "timeline_constraints",
                "proposed_change_status": "NEW",
            },
        ],
        "question_updates": [],
        "clarification_questions": [],
        "conflicts": [],
    }

    responses = [
        SimpleNamespace(text=json.dumps(s1_payload)),
        SimpleNamespace(text=json.dumps(s2_payload)),
    ]
    call_idx = 0

    async def create_response(**_):
        nonlocal call_idx
        resp = responses[call_idx]
        call_idx += 1
        return resp

    mock_client = _mock_client(create_response)
    for client in _build_client(test_settings, lambda _: mock_client):
        s1_resp = client.post("/api/analyze", json={"client_request": orig})
        assert s1_resp.status_code == 200
        s1 = AnalysisResponse.model_validate(s1_resp.json())
        assert "req-gap-integrations" in {r.id for r in s1.requirements}
        assert "## Client Clarification Questions" in s1.project_brief.rendered_markdown

        s2_resp = client.post(
            "/api/clarify",
            json={
                "original_request": orig,
                "latest_clarification_response": clar_text,
                "previous_analysis": s1.model_dump(),
            },
        )
        assert s2_resp.status_code == 200
        s2 = AnalysisResponse.model_validate(s2_resp.json())
        assert s2.original_request == orig

        s2_ids = {r.id for r in s2.requirements}
        assert "req-gap-integrations" not in s2_ids
        assert "r-email" in s2_ids

        # Integrations question from Stage 1 must be answered and must not repeat
        assert s2.clarification_summary is not None
        integ_res = next(
            res for res in s2.clarification_summary.question_resolutions
            if res.target_item_id == "req-gap-integrations"
        )
        assert integ_res.resolution_status == ClarificationResolutionStatus.ANSWERED

        brief_md = s2.project_brief.rendered_markdown
        assert "## Client Clarification Questions" in brief_md
        assert "## Future-Phase Scope Notes" in brief_md
        assert "Shipping-provider integration" in brief_md
        questions_section = brief_md.split("## Client Clarification Questions", 1)[1].split("## Developer Implementation Notes", 1)[0]
        assert "Third-party integrations and notifications" not in questions_section
        assert "SMS" not in questions_section
        assert "Accounting" not in questions_section
        assert "Shipping-provider integration" not in questions_section
        assert "Caching Layer Architecture" not in questions_section

        # Remaining unresolved CLIENT questions still appear in Project Brief with severity & client-friendly wording
        assert any(q.target_item_id == "req-gap-payments" for q in s2.clarification_questions)
        assert "Payments and financial workflows" in questions_section
        assert "[High severity]" in questions_section
        assert "Caching Layer Architecture" in brief_md.split("## Developer Implementation Notes", 1)[1]
