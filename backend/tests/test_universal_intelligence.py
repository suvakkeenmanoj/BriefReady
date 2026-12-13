"""Universal domain-agnostic requirement intelligence and adversarial regression tests."""

from collections.abc import Generator
import json
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.api.analyze import get_gemini_extractor
from app.core.config import Settings, get_settings
from app.main import create_app
from app.schemas.brief import (
    AnalysisResponse,
    ClarificationResolutionStatus,
    ConflictRelationship,
    DecisionOwner,
    EvidenceSourceId,
    EvidenceStatus,
    ExtractedAnalysisPayload,
    ExtractedClarificationCandidate,
    ExtractedRequirementCandidate,
    RequirementChangeStatus,
    RequirementItem,
    RequirementStatus,
)
from app.services.brief_builder import (
    build_analysis_response,
    build_clarification_questions,
)
from app.services.completeness import evaluate_completeness
from app.services.gemini_client import GeminiRequirementExtractor


def _build_api_client(settings: Settings, extractor: GeminiRequirementExtractor) -> Generator[TestClient, None, None]:
    test_app = create_app(settings)
    test_app.dependency_overrides[get_settings] = lambda: settings
    test_app.dependency_overrides[get_gemini_extractor] = lambda: extractor
    with TestClient(test_app) as client:
        yield client
    test_app.dependency_overrides.clear()


def test_cross_domain_terminology_disambiguation_no_false_shipping_or_commerce() -> None:
    """Adversarial #12: 'delivery' and 'order' in healthcare, education, manufacturing, and consulting must not trigger retail shipping."""
    non_commerce_scenarios = [
        (
            "healthcare",
            "Build a clinic appointment and patient portal where clinicians review lab orders, "
            "track clinical care delivery metrics, and patients view visit summaries.",
        ),
        (
            "education",
            "Build a university course enrollment and lecture delivery portal where students "
            "submit assignments and instructors publish grades.",
        ),
        (
            "manufacturing",
            "Build a factory shop-floor workflow app for plant operators and line supervisors "
            "to track manufacturing work orders, quality inspections, and equipment repairs.",
        ),
        (
            "consulting_research",
            "Build a consulting and research grant review portal for principal investigators "
            "and reviewers to approve milestone deliverable handoffs and data delivery schedules.",
        ),
        (
            "government_public",
            "Build a municipal citizen permit and licensing portal for applicants and caseworkers "
            "requiring FedRAMP compliance, WCAG accessibility, and formal service delivery reporting.",
        ),
        (
            "marketing_advertising",
            "Build an advertising campaign analytics workspace for clients and account managers "
            "to track creative assets, media spend, and campaign report delivery.",
        ),
    ]

    for label, request in non_commerce_scenarios:
        outcome = evaluate_completeness(request, [])
        gap_ids = {item.id for item in outcome.requirements}
        assert "req-gap-delivery_fulfillment" not in gap_ids, label
        assert "req-gap-payments" not in gap_ids, label

        questions, _ = build_clarification_questions(
            outcome.requirements,
            suggested_questions=outcome.suggested_questions,
            original_request=request,
        )
        for q in questions:
            lowered = q.question.lower()
            assert "guest checkout" not in lowered, label
            assert "shipping" not in lowered, label
            assert "daily orders" not in lowered, label
            assert "photos on the site" not in lowered, label


def test_subjective_qualitative_and_quantified_claims_classified_universally() -> None:
    """Adversarial #7 & #11: Unquantified speed/service/efficiency stay UNCLEAR while quantified SLAs stay CONFIRMED."""
    raw_request = (
        "Build a logistics fleet dispatch portal. Provide excellent customer service. "
        "The system should be fast. Improve operational efficiency. "
        "Support mobile and desktop browsers, include daily CSV trip export, and return search results under 250ms."
    )
    payload = ExtractedAnalysisPayload(
        requirements=[
            ExtractedRequirementCandidate(
                id="req-service",
                title="Customer Service Excellence",
                description="Provide excellent customer service.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="Provide excellent customer service.",
            ),
            ExtractedRequirementCandidate(
                id="req-speed",
                title="Fast System Performance",
                description="System should run fast.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="The system should be fast.",
            ),
            ExtractedRequirementCandidate(
                id="req-efficiency",
                title="Operational Efficiency Improvement",
                description="Improve operational efficiency across dispatch teams.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="Improve operational efficiency.",
            ),
            ExtractedRequirementCandidate(
                id="req-csv",
                title="Daily CSV Trip Export",
                description="Export daily trip logs in CSV format.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="include daily CSV trip export",
                category="functional_scope",
            ),
            ExtractedRequirementCandidate(
                id="req-sla",
                title="Fast Search Latency SLA",
                description="Search results return within 250ms.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="return search results under 250ms",
                category="acceptance_criteria",
            ),
        ],
        clarification_questions=[],
    )

    response = build_analysis_response(raw_request, payload)
    by_id = {req.id: req for req in response.requirements}

    # Qualitative claims without numbers/metrics are downgraded cleanly to UNCLEAR with preserved quotes
    for subj_id in ("req-service", "req-speed", "req-efficiency"):
        assert by_id[subj_id].status == RequirementStatus.UNCLEAR
        assert by_id[subj_id].evidence_status == EvidenceStatus.VERIFIED
        assert by_id[subj_id].evidence_quote is not None

    # Concrete deliverables & quantified latency SLA remain CONFIRMED
    assert by_id["req-csv"].status == RequirementStatus.CONFIRMED
    assert by_id["req-sla"].status == RequirementStatus.CONFIRMED

    deliverable_sources = {d.source_requirement_id for d in response.project_brief.deliverables}
    assert "req-csv" in deliverable_sources
    assert "req-service" not in deliverable_sources
    assert "req-speed" not in deliverable_sources
    assert "req-efficiency" not in deliverable_sources

    q_by_target = {q.target_item_id: q.question for q in response.clarification_questions}
    assert "response times" in q_by_target["req-service"].lower()
    assert "manual steps" in q_by_target["req-efficiency"].lower()
    assert "under" in q_by_target["req-speed"].lower()


def test_definite_future_phase_deferral_vs_uncertain_possibility_universal() -> None:
    """Adversarial #5 & #6: Definite deferrals become scope notes; uncertain 'haven't decided' future ideas ask clarification."""
    raw_request = (
        "Build a hospitality hotel reservation and check-in portal for guests and front-desk staff. "
        "Target launch is within 10 weeks with a budget of $30,000. "
        "Housekeeping tablet mode will be implemented in Phase 2. "
        "We plan to introduce loyalty points after launch. "
        "Automated valet notifications is postponed until the next release. "
        "We may add multilingual tour guides later, but haven't decided whether it is necessary."
    )
    payload = ExtractedAnalysisPayload(
        requirements=[
            ExtractedRequirementCandidate(
                id="req-booking",
                title="Hotel Reservation and Check-In Portal",
                description="Guests reserve rooms and front-desk staff manage check-in.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="hospitality hotel reservation and check-in portal for guests and front-desk staff.",
                category="functional_scope",
            ),
            ExtractedRequirementCandidate(
                id="req-budget",
                title="Project Budget",
                description="Budget is $30,000.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="budget of $30,000",
                category="budget",
            ),
            ExtractedRequirementCandidate(
                id="req-timeline",
                title="Target Launch Timeline",
                description="Launch within 10 weeks.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="within 10 weeks",
                category="timeline_constraints",
            ),
            ExtractedRequirementCandidate(
                id="req-p2-housekeeping",
                title="Housekeeping Tablet Mode",
                description="Housekeeping tablet interface scheduled for Phase 2.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="Housekeeping tablet mode will be implemented in Phase 2.",
                category="functional_scope",
            ),
            ExtractedRequirementCandidate(
                id="req-p2-loyalty",
                title="Guest Loyalty Points",
                description="Loyalty rewards introduced after launch.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="We plan to introduce loyalty points after launch.",
                category="functional_scope",
            ),
            ExtractedRequirementCandidate(
                id="req-p2-valet",
                title="Valet Notification Integration",
                description="Valet SMS notifications postponed until next release.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="Automated valet notifications is postponed until the next release.",
                category="integrations",
            ),
            ExtractedRequirementCandidate(
                id="req-uncertain-tours",
                title="Multilingual Tour Guides",
                description="Undecided optional tour-guide directory.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="We may add multilingual tour guides later, but haven't decided whether it is necessary.",
                category="functional_scope",
            ),
        ],
        clarification_questions=[],
    )

    response = build_analysis_response(raw_request, payload)
    by_id = {req.id: req for req in response.requirements}

    # Definite deferrals must NOT be confirmed deliverables or open client questions
    deliverable_ids = {d.source_requirement_id for d in response.project_brief.deliverables}
    assert deliverable_ids == {"req-booking"}
    for deferred_id in ("req-p2-housekeeping", "req-p2-loyalty", "req-p2-valet"):
        assert by_id[deferred_id].status == RequirementStatus.UNCLEAR
        assert deferred_id not in {q.target_item_id for q in response.clarification_questions}

    # Uncertain possibility ('haven't decided whether it is necessary') stays UNCLEAR and asks the client
    assert by_id["req-uncertain-tours"].status == RequirementStatus.UNCLEAR
    assert "req-uncertain-tours" in {q.target_item_id for q in response.clarification_questions}

    # Budget and timeline remain CONFIRMED and must NOT be poisoned by Phase 2 deferrals elsewhere in request
    assert "req-gap-budget" not in by_id
    assert "req-gap-timeline_constraints" not in by_id
    # Hospitality roles (guests + front-desk staff) cover users_roles without asking about retail checkout
    assert "req-gap-users_roles" not in by_id

    brief_md = response.project_brief.rendered_markdown
    assert "## Future-Phase Scope Notes" in brief_md
    assert "Housekeeping Tablet Mode" in brief_md
    assert "Guest Loyalty Points" in brief_md
    assert "Valet Notification Integration" in brief_md
    questions_section = brief_md.split("## Client Clarification Questions", 1)[1].split("## Deliverables Checklist", 1)[0]
    assert "Multilingual Tour Guides" in questions_section
    assert "Housekeeping Tablet Mode" not in questions_section
    assert "Guest Loyalty Points" not in questions_section
    assert "Valet Notification Integration" not in questions_section


def test_cross_sentence_multi_statement_and_partial_completeness_no_repetition() -> None:
    """Adversarial #1, #2, #3, #9: Separate sentences collectively answer decisions; partial answers ask only missing parts."""
    request = (
        "Build a B2B SaaS analytics portal on AWS for subscribing enterprise teams. "
        "First sentence gives confirmed scope. We run on a fixed-price contract. "
        "Second sentence states the approved project budget cap is $45,000. "
        "Acceptance requires passing UAT and SOC 2 compliance audit with 99.9% uptime. "
        "Handled in-house after launch by our operations team. "
        "Customers pay via Stripe monthly subscriptions."
    )
    verified = [
        RequirementItem(
            id="r-scope",
            title="Enterprise Analytics Portal",
            description="SaaS analytics dashboards on AWS for teams.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="B2B SaaS analytics portal on AWS",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="r-model",
            title="Fixed-Price Commercial Model",
            description="Fixed-price engagement structure.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="fixed-price contract",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="r-pay",
            title="Monthly Stripe Subscriptions",
            description="Customers pay via Stripe monthly subscriptions.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Customers pay via Stripe monthly subscriptions",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="r-missing-refund",
            title="Refund and Cancellation Policy",
            description="Subscription refund and cancellation window not defined.",
            status=RequirementStatus.MISSING,
        ),
    ]
    cats = {
        "r-scope": "infrastructure_hosting",
        "r-model": "budget",
        "r-pay": "payments",
        "r-missing-refund": "payments",
    }

    outcome = evaluate_completeness(request, verified, category_by_id=cats)
    ids = {r.id for r in outcome.requirements}

    # Budget collectively covered across r-model + separate budget sentence -> NO req-gap-budget
    assert "req-gap-budget" not in ids
    # Hosting, UAT+SOC2 acceptance, and in-house maintenance already answered -> NO false gaps
    assert "req-gap-infrastructure_hosting" not in ids
    assert "req-gap-acceptance_criteria" not in ids
    assert "req-gap-maintenance_support" not in ids
    # Only the genuinely missing refund sub-policy remains unresolved
    assert "r-missing-refund" in ids

    questions, _ = build_clarification_questions(
        outcome.requirements,
        candidates=[
            ExtractedClarificationCandidate(
                id="cq-vague",
                question="What specific scope is required?",
                target_item_id="r-missing-refund",
                rationale="Clarify refunds.",
            )
        ],
        suggested_questions=outcome.suggested_questions,
        category_by_id=cats,
        original_request=request,
    )
    q_by_target = {q.target_item_id: q.question for q in questions}
    assert "r-missing-refund" in q_by_target
    # Vague Gemini stub rejected and replaced by targeted refund/cancellation question without re-asking Stripe
    assert "what specific scope is required" not in q_by_target["r-missing-refund"].lower()
    assert "refund" in q_by_target["r-missing-refund"].lower()


def test_partial_delivery_and_budget_questions_never_repeat_confirmed_parts() -> None:
    """Section 3 & 4: Partial answers suppress repeated prompts and ask strictly about missing sub-parts."""
    # Budget amount known, milestone schedule missing
    outcome_budget = evaluate_completeness(
        "Build a custom CRM portal. Total budget is $60,000.",
        [
            RequirementItem(
                id="r-crm",
                title="Custom CRM Portal",
                description="CRM system.",
                status=RequirementStatus.CONFIRMED,
                evidence_quote="custom CRM portal",
                evidence_status=EvidenceStatus.VERIFIED,
            ),
            RequirementItem(
                id="m-mile",
                title="Milestone Payment Schedule",
                description="Clarify payment schedule across project milestones.",
                status=RequirementStatus.MISSING,
            ),
        ],
        {"r-crm": "functional_scope", "m-mile": "budget"},
    )
    qs_budget, _ = build_clarification_questions(
        outcome_budget.requirements,
        suggested_questions=outcome_budget.suggested_questions,
        category_by_id={"r-crm": "functional_scope", "m-mile": "budget"},
    )
    q_budget = {q.target_item_id: q.question for q in qs_budget}["m-mile"].lower()
    assert "milestone" in q_budget
    assert "total budget" not in q_budget

    # Ecommerce: nationwide coverage & flat fee confirmed -> ask ONLY about courier/fulfillment partners (and not special handling for books)
    outcome_del = evaluate_completeness(
        "Build an online bookstore selling paperback books with nationwide shipping and a flat $5 shipping fee.",
        [
            RequirementItem(
                id="r-books",
                title="Online Bookstore",
                description="Sell paperback books online with nationwide shipping and flat $5 shipping fee.",
                status=RequirementStatus.CONFIRMED,
                evidence_quote="nationwide shipping and a flat $5 shipping fee",
                evidence_status=EvidenceStatus.VERIFIED,
            )
        ],
        {"r-books": "delivery_fulfillment"},
    )
    assert "req-gap-delivery_fulfillment" not in {r.id for r in outcome_del.requirements}

    outcome_partial_del = evaluate_completeness(
        "Build an online bookstore selling paperback books with nationwide shipping.",
        [
            RequirementItem(
                id="r-books",
                title="Online Bookstore",
                description="Sell paperback books online with nationwide shipping.",
                status=RequirementStatus.CONFIRMED,
                evidence_quote="nationwide shipping",
                evidence_status=EvidenceStatus.VERIFIED,
            )
        ],
        {"r-books": "delivery_fulfillment"},
    )
    del_q = outcome_partial_del.suggested_questions["req-gap-delivery_fulfillment"][0].lower()
    assert "shipping coverage" not in del_q
    assert "delivery fee rules" in del_q
    assert "special handling" not in del_q


def test_finance_developer_ownership_and_compliance_severity_universal() -> None:
    """Domain #4 & Adversarial #8: Financial compliance gets High severity for client while DB/caching stay developer-owned."""
    raw_request = (
        "Build a fintech loan underwriting portal for borrowers and loan officers with KYC/AML identity checks "
        "and SOX audit logging. Visual button hover styling can be polished later."
    )
    payload = ExtractedAnalysisPayload(
        requirements=[
            ExtractedRequirementCandidate(
                id="req-underwrite",
                title="Loan Underwriting Portal",
                description="Borrowers submit loan applications and officers review cases.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="fintech loan underwriting portal for borrowers and loan officers",
                category="functional_scope",
            ),
            ExtractedRequirementCandidate(
                id="req-db-stack",
                title="Database Engine and Caching Layer",
                description="Choose relational database engine and internal caching architecture.",
                proposed_status=RequirementStatus.MISSING,
                evidence_quote=None,
            ),
            ExtractedRequirementCandidate(
                id="req-kyc",
                title="KYC/AML Retention Policy",
                description="KYC/AML identity verification and regulatory retention rules needed.",
                proposed_status=RequirementStatus.MISSING,
                evidence_quote=None,
                category="security_privacy",
            ),
            ExtractedRequirementCandidate(
                id="req-hover",
                title="Button Hover Color Preference",
                description="Clarify preferred button hover color shade.",
                proposed_status=RequirementStatus.UNCLEAR,
                evidence_quote="Visual button hover styling can be polished later.",
                category="design_ux",
            ),
        ],
        clarification_questions=[
            ExtractedClarificationCandidate(
                id="q-db",
                question="Which database engine and caching architecture should we use?",
                target_item_id="req-db-stack",
                rationale="Database choice.",
            )
        ],
    )

    response = build_analysis_response(raw_request, payload)
    by_id = {r.id: r for r in response.requirements}
    assert by_id["req-db-stack"].decision_owner == DecisionOwner.DEVELOPER
    assert by_id["req-kyc"].decision_owner == DecisionOwner.CLIENT

    q_targets = {q.target_item_id for q in response.clarification_questions}
    assert "req-db-stack" not in q_targets
    assert "req-kyc" in q_targets

    prio_by_req = {d.related_requirement_id: d for d in response.prioritized_decisions}
    assert prio_by_req["req-kyc"].priority.value == "HIGH"
    assert prio_by_req["req-hover"].priority.value == "LOW"
    assert prio_by_req["req-db-stack"].linked_question_id is None

    md = response.project_brief.rendered_markdown
    assert "## Developer Implementation Notes" in md
    assert "Database Engine and Caching Layer" in md
    q_section = md.split("## Client Clarification Questions", 1)[1].split("## Developer Implementation Notes", 1)[0]
    assert "Database Engine" not in q_section
    assert "KYC/AML Retention Policy" in q_section
    assert "[High severity]" in q_section


def test_multi_turn_clarification_decision_change_conflict_and_provenance(test_settings: Settings) -> None:
    """Section 5 & Adversarial #4 & #10: Across 3 turns, changed/superseded decisions clear, conflicts trigger review, provenance endures."""
    orig = (
        "Build a construction permit and site inspection portal for contractors and city inspectors. "
        "Support iPad offline mode for inspectors. Total project budget cap is $25,000."
    )
    s1_payload = {
        "requirements": [
            {
                "id": "r-portal",
                "title": "Construction Permit Portal",
                "description": "Manage building permits and inspections for contractors and inspectors.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "construction permit and site inspection portal for contractors and city inspectors.",
                "category": "functional_scope",
            },
            {
                "id": "r-offline",
                "title": "Inspector Offline Mode",
                "description": "Support iPad offline inspection caching.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "Support iPad offline mode for inspectors.",
                "category": "functional_scope",
            },
            {
                "id": "r-budget",
                "title": "Project Budget Cap",
                "description": "Total project budget cap is $25,000.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "Total project budget cap is $25,000.",
                "category": "budget",
            },
            {
                "id": "r-timeline-tbd",
                "title": "Launch Schedule TBD",
                "description": "Target launch date is undecided.",
                "proposed_status": "UNCLEAR",
                "evidence_quote": None,
                "category": "timeline_constraints",
            },
        ],
        "clarification_questions": [
            {
                "id": "q-s1-time",
                "question": "When do you want the permit portal to launch?",
                "target_item_id": "r-timeline-tbd",
                "rationale": "Timeline missing.",
            }
        ],
    }

    # Turn 2: Client drops offline mode, sets concrete 12-week launch, settles hosting -> resolves earlier timeline question!
    s2_clar = (
        "Remove the iPad offline mode; inspectors will work online in browsers only. "
        "Target launch is within 12 weeks and we will host on Azure with our internal IT team managing deployment."
    )
    s2_payload = {
        "requirements": [
            {
                "id": "r-offline",
                "title": "Inspector Offline Mode",
                "description": "iPad offline mode cancelled in favor of browser-only inspection.",
                "proposed_status": "CONFIRMED",
                "replaces_requirement_id": "r-offline",
                "source_id": "latest_clarification_response",
                "evidence_quote": "Remove the iPad offline mode",
                "proposed_change_status": "SUPERSEDED",
                "category": "functional_scope",
            },
            {
                "id": "r-launch-fixed",
                "title": "Confirmed 12-Week Launch Window",
                "description": "Launch within 12 weeks.",
                "proposed_status": "CONFIRMED",
                "source_id": "latest_clarification_response",
                "evidence_quote": "Target launch is within 12 weeks",
                "proposed_change_status": "NEW",
                "category": "timeline_constraints",
            },
            {
                "id": "r-host-azure",
                "title": "Azure Hosting & Internal IT Ownership",
                "description": "Host on Azure managed by internal IT team.",
                "proposed_status": "CONFIRMED",
                "source_id": "latest_clarification_response",
                "evidence_quote": "host on Azure with our internal IT team managing deployment.",
                "proposed_change_status": "NEW",
                "category": "infrastructure_hosting",
            },
        ],
        "question_updates": [
            {
                "previous_question_id": "q-s1-time",
                "target_item_id": "r-timeline-tbd",
                "proposed_resolution": "ANSWERED",
                "evidence_quote": "Target launch is within 12 weeks",
                "explanation": "Client confirmed a concrete 12-week target launch.",
            }
        ],
        "clarification_questions": [],
        "conflicts": [],
    }

    # Turn 3: Client submits a conflicting minimum spend ($40,000) vs Turn 1 ($25,000 cap) -> conflict flagged, earlier Azure provenance preserved
    s3_clar = "Actually the mandatory Phase 1 contract budget minimum must be $40,000."
    s3_payload = {
        "requirements": [
            {
                "id": "r-budget-min",
                "title": "Minimum Phase 1 Contract Budget",
                "description": "Mandatory minimum spend of $40,000.",
                "proposed_status": "CONFIRMED",
                "source_id": "latest_clarification_response",
                "evidence_quote": "minimum must be $40,000.",
                "proposed_change_status": "NEW",
                "category": "budget",
            }
        ],
        "question_updates": [],
        "clarification_questions": [],
        "conflicts": [
            {
                "id": "conf-budget",
                "title": "Conflicting Total Budget Cap vs. Minimum Spend",
                "involved_requirement_ids": ["r-budget", "r-budget-min"],
                "proposed_relationship": "CONTRADICTION",
                "explanation": "Original cap of $25,000 conflicts with the newly stated $40,000 minimum.",
                "evidence_passages": [
                    {
                        "source_id": "original_request",
                        "quote": "Total project budget cap is $25,000.",
                    },
                    {
                        "source_id": "latest_clarification_response",
                        "quote": "minimum must be $40,000.",
                    },
                ],
                "clarification_question": "Should the Phase 1 budget cap be revised upward to match the $40,000 minimum?",
            }
        ],
    }

    scripted = [s1_payload, s2_payload, s3_payload]
    idx = 0

    async def fake_generate(**_):
        nonlocal idx
        resp = SimpleNamespace(text=json.dumps(scripted[idx]))
        idx += 1
        return resp

    mock_client = SimpleNamespace(
        aio=SimpleNamespace(
            models=SimpleNamespace(generate_content=fake_generate)
        )
    )
    extractor = GeminiRequirementExtractor(test_settings, client_factory=lambda _: mock_client)
    for client in _build_api_client(test_settings, extractor):
        # Turn 1
        r1 = client.post("/api/analyze", json={"client_request": orig})
        assert r1.status_code == 200
        s1 = AnalysisResponse.model_validate(r1.json())
        assert "r-offline" in {d.source_requirement_id for d in s1.project_brief.deliverables}

        # Turn 2
        r2 = client.post(
            "/api/clarify",
            json={
                "original_request": orig,
                "latest_clarification_response": s2_clar,
                "previous_analysis": s1.model_dump(),
            },
        )
        assert r2.status_code == 200
        s2 = AnalysisResponse.model_validate(r2.json())
        assert s2.original_request == orig
        s2_by_id = {r.id: r for r in s2.requirements}
        # Superseded offline mode removed from deliverables and moved to Superseded section
        assert s2_by_id["r-offline"].change_status == RequirementChangeStatus.SUPERSEDED
        assert "r-offline" not in {d.source_requirement_id for d in s2.project_brief.deliverables}
        assert "## Superseded / Removed from Scope" in s2.project_brief.rendered_markdown
        assert "Inspector Offline Mode" in s2.project_brief.rendered_markdown
        # Answered Stage 1 vague timeline stub no longer appears in Unresolved Decisions or Client Clarification Questions
        assert "r-timeline-tbd" not in {q.target_item_id for q in s2.clarification_questions}
        assert all("Launch Schedule TBD" not in u for u in s2.project_brief.unresolved_decisions)
        assert s2.clarification_summary is not None
        timeline_res = next(
            r for r in s2.clarification_summary.question_resolutions if r.target_item_id == "r-timeline-tbd"
        )
        assert timeline_res.resolution_status == ClarificationResolutionStatus.ANSWERED

        # Turn 3
        r3 = client.post(
            "/api/clarify",
            json={
                "original_request": orig,
                "latest_clarification_response": s3_clar,
                "previous_analysis": s2.model_dump(),
            },
        )
        assert r3.status_code == 200
        s3 = AnalysisResponse.model_validate(r3.json())
        assert s3.original_request == orig

        # Prior accepted Azure evidence rolls forward cleanly to previous_accepted_stage provenance
        s3_by_id = {r.id: r for r in s3.requirements}
        assert any(
            ev.source_id == EvidenceSourceId.PREVIOUS_ACCEPTED_STAGE
            for ev in s3_by_id["r-host-azure"].evidence_items
        )
        assert s3_by_id["r-portal"].status == RequirementStatus.CONFIRMED

        # Cross-stage budget contradiction detected, visible, and linked in Brief Client Clarification Questions
        assert len(s3.conflicts) >= 1
        assert s3.conflicts[0].relationship == ConflictRelationship.CONTRADICTION
        assert "budget" in s3.project_brief.rendered_markdown.lower()
        assert "## Client Clarification Questions" in s3.project_brief.rendered_markdown


def test_single_sentence_multiple_requirements_decompose_with_exact_offsets_and_brief_sync() -> None:
    """Adversarial #11: Independent concrete + subjective subfacets in one sentence split cleanly with exact offsets."""
    raw_request = (
        "Build a university attendance portal where instructors record attendance and export CSV sheets, "
        "which must work properly on mobile phones and desktops and provide a simple, attractive design "
        "reflecting our university brand."
    )
    payload = ExtractedAnalysisPayload(
        requirements=[
            ExtractedRequirementCandidate(
                id="req-att",
                title="Attendance Recording and CSV Export",
                description="Instructors record attendance and export CSV sheets.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="instructors record attendance and export CSV sheets",
                category="functional_scope",
            ),
            ExtractedRequirementCandidate(
                id="req-ux",
                title="Responsive Mobile/Desktop and University Brand Design",
                description="Mobile and desktop browser support with simple attractive university brand design.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote=(
                    "work properly on mobile phones and desktops and provide a simple, attractive design "
                    "reflecting our university brand."
                ),
                category="design_ux",
            ),
        ],
        clarification_questions=[],
    )

    response = build_analysis_response(raw_request, payload)
    by_id = {r.id: r for r in response.requirements}
    by_sub = {r.subfacet_key: r for r in response.requirements if r.subfacet_key}

    assert by_id["req-att"].status == RequirementStatus.CONFIRMED
    assert by_sub["responsive_support"].status == RequirementStatus.CONFIRMED
    assert by_sub["design_simplicity"].status == RequirementStatus.UNCLEAR
    assert by_sub["visual_aesthetic"].status == RequirementStatus.UNCLEAR

    # Exact substring slice invariant holds across every verified evidence span
    for req in response.requirements:
        for ev in req.evidence_items:
            if ev.source_id == EvidenceSourceId.ORIGINAL_REQUEST and ev.start_offset is not None and ev.end_offset is not None:
                assert raw_request[ev.start_offset : ev.end_offset] == ev.quote

    deliverable_titles = {d.title for d in response.project_brief.deliverables}
    assert "Attendance Recording and CSV Export" in deliverable_titles
    assert "Responsive mobile and desktop support" in deliverable_titles
    assert "Simple design" not in deliverable_titles
    assert "Attractive visual appearance" not in deliverable_titles

    brief_md = response.project_brief.rendered_markdown
    assert "## Client Clarification Questions" in brief_md
    assert "Simple design" in brief_md.split("## Client Clarification Questions", 1)[1]


def test_manufacturing_clarify_deferred_future_phase_performance_risk_and_device_context(
    test_settings: Settings,
) -> None:
    """Manufacturing E2E: clarified Phase 2 deferral exits priority queue/questions/unresolved while keeping history & evidence, and performance risk avoids styling/ecommerce noise."""
    orig = (
        "Build a manufacturing operations web application for plant operators and line supervisors "
        "to track production work orders, machine downtime, and finished-product shipment schedules "
        "on shop-floor tablets and desktop terminals. System response must be fast."
    )
    s1_payload = {
        "requirements": [
            {
                "id": "r-workorders",
                "title": "Shop-Floor Work Orders",
                "description": "Track production work orders and downtime across shifts.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "track production work orders, machine downtime",
                "category": "functional_scope",
            },
            {
                "id": "r-predictive-oee",
                "title": "Predictive Maintenance OEE Forecasting",
                "description": "Forecast unplanned downtime with predictive analytics.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "finished-product shipment schedules",
                "category": "integrations",
            },
            {
                "id": "r-perf",
                "title": "Dashboard Speed Expectations",
                "description": "Dashboard must run fast on shop floor.",
                "proposed_status": "UNCLEAR",
                "evidence_quote": "System response must be fast.",
                "category": "design_ux",
            },
        ],
        "clarification_questions": [],
    }

    clar_text = (
        "Target response time under 500ms for work order updates. "
        "Predictive Maintenance OEE Forecasting will be Phase 2 and is not part of the current scope."
    )
    s2_payload = {
        "requirements": [
            {
                "id": "r-perf",
                "title": "Dashboard Speed Expectations",
                "description": "Work order updates respond under 500ms.",
                "proposed_status": "CONFIRMED",
                "replaces_requirement_id": "r-perf",
                "source_id": "latest_clarification_response",
                "evidence_quote": "Target response time under 500ms for work order updates.",
                "category": "acceptance_criteria",
                "proposed_change_status": "CHANGED",
            },
            {
                "id": "r-predictive-oee",
                "title": "Predictive Maintenance OEE Forecasting",
                "description": "Forecast unplanned downtime moved to Phase 2.",
                "proposed_status": "CONFIRMED",
                "replaces_requirement_id": "r-predictive-oee",
                "source_id": "latest_clarification_response",
                "evidence_quote": "Predictive Maintenance OEE Forecasting will be Phase 2 and is not part of the current scope.",
                "category": "integrations",
                "proposed_change_status": "CHANGED",
            },
            {
                "id": "r-mobile-alerts",
                "title": "Shift Handover Push Alerts",
                "description": "Supervisor mobile handover alerts postponed until the next release.",
                "proposed_status": "CONFIRMED",
                "source_id": "latest_clarification_response",
                "evidence_quote": "Target response time under 500ms",
                "category": "integrations",
                "proposed_change_status": "NEW",
            },
        ],
        "question_updates": [],
        "clarification_questions": [],
        "conflicts": [],
    }
    # Use clean verbatim sentence for r-mobile-alerts in Stage 2
    clar_text_full = (
        f"{clar_text} Shift handover push alerts are postponed until the next release."
    )
    s2_payload["requirements"][2]["evidence_quote"] = (
        "Shift handover push alerts are postponed until the next release."
    )

    scripted = [s1_payload, s2_payload]
    idx = 0

    async def fake_generate(**_):
        nonlocal idx
        resp = SimpleNamespace(text=json.dumps(scripted[idx]))
        idx += 1
        return resp

    mock_client = SimpleNamespace(
        aio=SimpleNamespace(models=SimpleNamespace(generate_content=fake_generate))
    )
    extractor = GeminiRequirementExtractor(test_settings, client_factory=lambda _: mock_client)
    for client in _build_api_client(test_settings, extractor):
        r1 = client.post("/api/analyze", json={"client_request": orig})
        assert r1.status_code == 200
        s1 = AnalysisResponse.model_validate(r1.json())
        s1_by_id = {r.id: r for r in s1.requirements}

        # Stage 1 performance item gets manufacturing operational risk, never visual/ecommerce noise
        assert s1_by_id["r-perf"].status == RequirementStatus.UNCLEAR
        assert s1_by_id["r-perf"].risk_if_unresolved is not None
        assert "production delays" in s1_by_id["r-perf"].risk_if_unresolved.lower()
        assert "visual" not in (s1_by_id["r-perf"].impact_reason or "").lower()
        assert "styling" not in (s1_by_id["r-perf"].risk_if_unresolved or "").lower()
        for dec in s1.prioritized_decisions:
            assert "e-commerce" not in dec.reason.lower()
            assert "storefront" not in dec.reason.lower()
        for q in s1.clarification_questions:
            assert "logo" not in q.question.lower()
            assert "brand colors" not in q.question.lower()
        assert "req-gap-design_ux" not in s1_by_id

        # Stage 2 clarification defers OEE forecasting and handover push alerts to Phase 2
        r2 = client.post(
            "/api/clarify",
            json={
                "original_request": orig,
                "latest_clarification_response": clar_text_full,
                "previous_analysis": s1.model_dump(),
            },
        )
        assert r2.status_code == 200
        s2 = AnalysisResponse.model_validate(r2.json())
        s2_by_id = {r.id: r for r in s2.requirements}

        for def_id in ("r-predictive-oee", "r-mobile-alerts"):
            item = s2_by_id[def_id]
            assert item.status == RequirementStatus.UNCLEAR
            assert item.is_future_phase is True
            assert item.evidence_status == EvidenceStatus.VERIFIED
            assert item.evidence_items
            assert def_id not in {d.related_requirement_id for d in s2.prioritized_decisions}
            assert def_id not in {q.target_item_id for q in s2.clarification_questions}
            assert def_id not in {d.source_requirement_id for d in s2.project_brief.deliverables}

        assert all(
            "Predictive Maintenance" not in u and "Shift Handover Push Alerts" not in u
            for u in s2.project_brief.unresolved_decisions
        )
        assert any("Predictive Maintenance" in note for note in s2.project_brief.future_phase_scope)
        assert any("Shift Handover Push Alerts" in note for note in s2.project_brief.future_phase_scope)
        assert "## Future-Phase Scope Notes" in s2.project_brief.rendered_markdown
        assert s2.clarification_summary is not None
        assert "Predictive Maintenance OEE Forecasting" in s2.clarification_summary.changed_requirements


def test_healthcare_ecommerce_education_domain_specific_briefs_and_future_isolation(
    test_settings: Settings,
) -> None:
    """Issues 1–4 regression across healthcare, e-commerce, and education via POST /api/analyze."""
    cases = [
        (
            "healthcare",
            "Build a clinic appointment portal for patients and clinicians. System should run fast. Mobile waitlist app will be Phase 2.",
            "delayed patient workflows",
            "Mobile waitlist app will be Phase 2.",
            False,
        ),
        (
            "ecommerce",
            "Build an online boutique store selling handmade candles. Checkout should run fast. Gift wrapping customization will be implemented in Phase 2.",
            "slower shopping",
            "Gift wrapping customization will be implemented in Phase 2.",
            True,
        ),
        (
            "education",
            "Build a university course portal where students submit assignments and instructors grade work. System must load fast. Alumni networking feed is scheduled for Phase 2.",
            "disrupted learning",
            "Alumni networking feed is scheduled for Phase 2.",
            False,
        ),
    ]

    for label, raw_request, expected_perf_risk, deferred_quote, expect_consumer_ux_gap in cases:
        perf_quote = next(
            part.strip()
            for part in raw_request.split(".")
            if "fast" in part.lower()
        )
        core_quote = raw_request.split(".")[0].strip()
        llm_payload = {
            "requirements": [
                {
                    "id": "r-core",
                    "title": "Core Platform Workflow",
                    "description": "Primary platform workflows.",
                    "proposed_status": "CONFIRMED",
                    "evidence_quote": core_quote,
                    "category": "functional_scope",
                },
                {
                    "id": "r-perf",
                    "title": "Fast System Performance",
                    "description": "Clarify response speed under load.",
                    "proposed_status": "UNCLEAR",
                    "evidence_quote": perf_quote,
                    "category": "design_ux",
                },
                {
                    "id": "r-future",
                    "title": "Deferred Phase 2 Capability",
                    "description": "Capability moved to Phase 2.",
                    "proposed_status": "CONFIRMED",
                    "evidence_quote": deferred_quote,
                    "category": "functional_scope",
                },
            ],
            "clarification_questions": [],
        }

        async def fake_generate(payload=llm_payload, **_):
            return SimpleNamespace(text=json.dumps(payload))

        mock_client = SimpleNamespace(
            aio=SimpleNamespace(models=SimpleNamespace(generate_content=fake_generate))
        )
        extractor = GeminiRequirementExtractor(test_settings, client_factory=lambda _: mock_client)
        for client in _build_api_client(test_settings, extractor):
            resp = client.post("/api/analyze", json={"client_request": raw_request})
            assert resp.status_code == 200, (label, resp.text)
            res = AnalysisResponse.model_validate(resp.json())
            by_id = {r.id: r for r in res.requirements}

            assert by_id["r-future"].is_future_phase is True, label
            assert "r-future" not in {d.related_requirement_id for d in res.prioritized_decisions}, label
            assert "r-future" not in {q.target_item_id for q in res.clarification_questions}, label
            assert "r-future" not in {d.source_requirement_id for d in res.project_brief.deliverables}, label
            assert any("Deferred Phase 2 Capability" in x for x in res.project_brief.future_phase_scope), label
            assert all("Deferred Phase 2 Capability" not in u for u in res.project_brief.unresolved_decisions), label

            perf_dec = next(d for d in res.prioritized_decisions if d.related_requirement_id == "r-perf")
            assert expected_perf_risk in perf_dec.risk_if_unresolved.lower(), (label, perf_dec.risk_if_unresolved)
            assert "styling adjustments" not in perf_dec.risk_if_unresolved.lower(), label
            if label != "ecommerce":
                assert "e-commerce" not in perf_dec.reason.lower(), label
                assert "storefront" not in perf_dec.reason.lower(), label
            if expect_consumer_ux_gap:
                assert any(
                    "logo" in q.question.lower() or "brand" in q.question.lower()
                    for q in res.clarification_questions
                )
            else:
                assert not any(
                    "logo" in q.question.lower() or "brand colors" in q.question.lower()
                    for q in res.clarification_questions
                ), label
