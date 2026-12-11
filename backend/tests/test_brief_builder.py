"""Unit tests for confirmed-only brief assembly, deliverables, and clarification links."""

from pydantic import ValidationError
import pytest

from app.schemas import (
    ClarificationQuestion,
    ConflictItem,
    ConflictRelationship,
    ConflictResolutionStatus,
    EvidenceItem,
    EvidenceSourceId,
    EvidenceStatus,
    ExtractedAnalysisPayload,
    ExtractedClarificationCandidate,
    ExtractedConflictCandidate,
    ExtractedConflictEvidenceCandidate,
    ExtractedRequirementCandidate,
    RequirementItem,
    RequirementStatus,
)
from app.services import (
    build_analysis_response,
    build_clarification_questions,
    build_deliverables,
    build_project_brief,
    is_deliverable_eligible,
)


def test_build_analysis_response_preserves_original_request_and_builds_confirmed_only_brief() -> None:
    """End-to-end verification and assembly keep only verified items in brief & deliverables."""
    raw_request = "\n  Build a patient booking site for Smile Dental.\nKeep it super fast.\n"
    payload = ExtractedAnalysisPayload(
        requirements=[
            ExtractedRequirementCandidate(
                id="req-1",
                title="Patient booking site",
                description="Web booking site for Smile Dental patients.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="patient booking site for Smile Dental",
            ),
            ExtractedRequirementCandidate(
                id="req-2",
                title="SMS reminders",
                description="Send Twilio SMS reminders.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="Send automated Twilio SMS reminders",  # fabricated!
            ),
            ExtractedRequirementCandidate(
                id="req-3",
                title="Performance expectations",
                description="What response time defines 'super fast'?",
                proposed_status=RequirementStatus.UNCLEAR,
                evidence_quote="super fast",
            ),
            ExtractedRequirementCandidate(
                id="req-4",
                title="Hosting & domain",
                description="Client has not specified hosting provider or domain.",
                proposed_status=RequirementStatus.MISSING,
            ),
        ],
        clarification_questions=[
            ExtractedClarificationCandidate(
                id="q-1",
                question="What page load time or latency target do you expect?",
                target_item_id="req-3",
                rationale="'Super fast' is subjective.",
            ),
            ExtractedClarificationCandidate(
                id="q-2",
                question="Where should the booking website be hosted?",
                target_item_id="req-4",
            ),
        ],
    )

    result = build_analysis_response(raw_request, payload)

    assert result.original_request == raw_request

    by_id = {req.id: req for req in result.requirements}
    assert by_id["req-1"].status == RequirementStatus.CONFIRMED
    assert by_id["req-2"].status == RequirementStatus.UNCLEAR
    assert by_id["req-2"].evidence_status == EvidenceStatus.UNSUPPORTED
    assert by_id["req-2"].evidence_quote is None
    assert by_id["req-3"].status == RequirementStatus.UNCLEAR
    assert by_id["req-3"].evidence_status == EvidenceStatus.VERIFIED
    assert by_id["req-4"].status == RequirementStatus.MISSING
    assert by_id["req-4"].evidence_quote is None

    # Deliverables come strictly from verified CONFIRMED requirements
    assert len(result.project_brief.deliverables) == 1
    assert result.project_brief.deliverables[0].source_requirement_id == "req-1"
    assert result.project_brief.deliverables[0].title == "Patient booking site"

    # Unconfirmed / downgraded items do not leak into confirmed scope
    assert len(result.project_brief.confirmed_scope) == 1
    assert "SMS reminders" not in " ".join(result.project_brief.confirmed_scope)
    assert any("[To be confirmed]" in line and "SMS reminders" in line for line in result.project_brief.unresolved_decisions)
    assert any("[To be confirmed]" in line and "Hosting & domain" in line for line in result.project_brief.unresolved_decisions)

    # Downgraded req-2 also receives a linked clarification question
    question_targets = {q.target_item_id: q for q in result.clarification_questions}
    assert set(question_targets.keys()) == {"req-2", "req-3", "req-4"}
    assert question_targets["req-2"].target_status == RequirementStatus.UNCLEAR
    assert question_targets["req-3"].target_status == RequirementStatus.UNCLEAR
    assert question_targets["req-4"].target_status == RequirementStatus.MISSING


def test_build_clarification_questions_ignores_unknown_and_confirmed_targets() -> None:
    """Invalid cross-references are rejected and uncovered UNCLEAR/MISSING items get fallback questions."""
    requirements = [
        RequirementItem(
            id="req-1",
            title="Login page",
            description="Email/password login.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="email/password login",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-2",
            title="Brand colors",
            description="Preferred color palette is unknown.",
            status=RequirementStatus.MISSING,
            evidence_quote=None,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
    ]
    candidates = [
        ExtractedClarificationCandidate(
            id="q-bad-1",
            question="Should login support OAuth?",
            target_item_id="req-1",
        ),
        ExtractedClarificationCandidate(
            id="q-bad-2",
            question="Orphan question?",
            target_item_id="req-999",
        ),
    ]

    questions, warnings = build_clarification_questions(requirements, candidates)

    assert len(warnings) == 2
    assert len(questions) == 1
    assert questions[0].target_item_id == "req-2"
    assert questions[0].target_status == RequirementStatus.MISSING
    assert "Brand colors" in questions[0].question


def test_build_project_brief_when_no_requirements_are_confirmed() -> None:
    """When zero requirements are confirmed, brief has no deliverables and marks everything [To be confirmed]."""
    requirements = [
        RequirementItem(
            id="req-1",
            title="Clean UI",
            description="User asked for a clean UI without specifics.",
            status=RequirementStatus.UNCLEAR,
            evidence_quote="clean UI",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-2",
            title="Budget",
            description="Project budget not provided.",
            status=RequirementStatus.MISSING,
            evidence_quote=None,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
    ]

    brief = build_project_brief(requirements)

    assert brief.confirmed_scope == []
    assert brief.deliverables == []
    assert len(brief.unresolved_decisions) == 2
    assert all("[To be confirmed]" in item for item in brief.unresolved_decisions)
    assert "No confirmed requirements were verified" in brief.summary
    assert "[To be confirmed]" in brief.rendered_markdown


def test_build_deliverables_excludes_unclear_and_missing_items() -> None:
    """Deliverables generator ignores UNCLEAR and MISSING items."""
    requirements = [
        RequirementItem(
            id="req-c",
            title="Contact form",
            description="Form with name, email, and message.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="contact form",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-u",
            title="Fast loading",
            description="No latency target.",
            status=RequirementStatus.UNCLEAR,
            evidence_quote=None,
            evidence_status=EvidenceStatus.UNSUPPORTED,
        ),
        RequirementItem(
            id="req-m",
            title="Analytics",
            description="Not mentioned.",
            status=RequirementStatus.MISSING,
            evidence_quote=None,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
    ]

    deliverables = build_deliverables(requirements)

    assert len(deliverables) == 1
    assert deliverables[0].source_requirement_id == "req-c"
    assert deliverables[0].completed is False


def test_round3_features_are_absent_from_clarification_and_brief_models() -> None:
    """ClarificationQuestion keeps impact/priority absent until M2 while M1 exposes conflicts."""
    assert "impact_level" not in ClarificationQuestion.model_fields
    assert "priority" not in ClarificationQuestion.model_fields
    assert "linked_conflict_id" in ClarificationQuestion.model_fields

    payload = ExtractedAnalysisPayload(
        requirements=[
            ExtractedRequirementCandidate(
                id="req-1",
                title="Free shipping",
                description="Offer free shipping.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="free shipping",
            )
        ],
        clarification_questions=[],
    )
    response = build_analysis_response("Please include free shipping on orders.", payload)
    dumped = response.model_dump()
    assert dumped["conflicts"] == []
    assert "change_history" not in dumped


def test_build_analysis_response_rejects_invalid_original_request() -> None:
    """Empty or malformed original requests fail validation before processing."""
    payload = ExtractedAnalysisPayload()

    with pytest.raises(ValidationError):
        build_analysis_response("   ", payload)


def test_build_clarification_questions_deduplicates_same_target_and_identical_prompts() -> None:
    """Duplicate questions for the same item or identical normalized wording are removed."""
    requirements = [
        RequirementItem(
            id="req-1",
            title="Budget",
            description="Total budget not specified.",
            status=RequirementStatus.MISSING,
            evidence_quote=None,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="req-2",
            title="Timeline",
            description="Launch timeline not specified.",
            status=RequirementStatus.MISSING,
            evidence_quote=None,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
    ]
    candidates = [
        ExtractedClarificationCandidate(
            id="q-1",
            question="What is your target budget?",
            target_item_id="req-1",
        ),
        ExtractedClarificationCandidate(
            id="q-2",
            question="What budget range do you have in mind?",
            target_item_id="req-1",
        ),
        ExtractedClarificationCandidate(
            id="q-3",
            question="What is your target budget?",
            target_item_id="req-2",
        ),
    ]

    questions, warnings = build_clarification_questions(
        requirements,
        candidates,
        suggested_questions={"req-2": ("What target launch date are you aiming for?", "Timeline matters.")},
    )

    assert warnings == []
    assert len(questions) == 2
    assert questions[0].target_item_id == "req-1"
    assert questions[0].question == "What is your target budget?"
    assert questions[1].target_item_id == "req-2"
    assert questions[1].question == "What target launch date are you aiming for?"


def test_build_clarification_questions_avoids_redundant_fallback_when_duplicate_prompt_removed() -> None:
    """Duplicate candidate prompts across overlapping items do not trigger a redundant fallback."""
    requirements = [
        RequirementItem(
            id="req-1",
            title="Project budget",
            description="Budget is missing.",
            status=RequirementStatus.MISSING,
            evidence_quote=None,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="req-2",
            title="Commercial budget cap",
            description="Budget cap is missing.",
            status=RequirementStatus.MISSING,
            evidence_quote=None,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="req-3",
            title="Target launch date",
            description="Launch timeline is missing.",
            status=RequirementStatus.MISSING,
            evidence_quote=None,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
    ]
    candidates = [
        ExtractedClarificationCandidate(
            id="q-1",
            question="What is your total project budget?",
            target_item_id="req-1",
        ),
        ExtractedClarificationCandidate(
            id="q-2",
            question="What is your total project budget?",
            target_item_id="req-2",
        ),
        ExtractedClarificationCandidate(
            id="q-3",
            question="When do you want to launch?",
            target_item_id="req-3",
        ),
    ]

    questions, _ = build_clarification_questions(requirements, candidates)

    assert len(questions) == 2
    assert [q.question for q in questions] == [
        "What is your total project budget?",
        "When do you want to launch?",
    ]


def test_confirmed_constraints_and_preconditions_are_excluded_from_deliverables() -> None:
    """Confirmed numeric/written budgets, domain ownership, timelines, and tech preferences stay in scope but not deliverables."""
    raw_request = (
        "Our total development budget is ₹1 lakh. Our budget is one lakh rupees. "
        "Our company already owns a registered domain. Please complete the website within 30 days. "
        "Must use FastAPI and Next.js. We already have an AWS account."
    )
    payload = ExtractedAnalysisPayload(
        requirements=[
            ExtractedRequirementCandidate(
                id="req-num-budget",
                title="Development Budget Limit",
                description="Total development budget capped at ₹1 lakh.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="Our total development budget is ₹1 lakh.",
                category="budget",
            ),
            ExtractedRequirementCandidate(
                id="req-word-budget",
                title="Fixed Budget",
                description="Budget fixed at one lakh rupees.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="Our budget is one lakh rupees.",
                category="budget",
            ),
            ExtractedRequirementCandidate(
                id="req-domain",
                title="Existing domain ownership",
                description="Client already owns the registered domain.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="Our company already owns a registered domain.",
                category="infrastructure_hosting",
            ),
            ExtractedRequirementCandidate(
                id="req-timeline",
                title="Project Delivery Schedule",
                description="Website completion requested within 30 days.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="Please complete the website within 30 days.",
                category="timeline_constraints",
            ),
            ExtractedRequirementCandidate(
                id="req-tech",
                title="Preferred Technology Stack",
                description="Must use FastAPI and Next.js.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="Must use FastAPI and Next.js.",
            ),
            ExtractedRequirementCandidate(
                id="req-infra",
                title="Existing AWS Infrastructure",
                description="Client already has an AWS account.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="We already have an AWS account.",
            ),
        ],
        clarification_questions=[],
    )

    response = build_analysis_response(raw_request, payload)

    assert all(req.status == RequirementStatus.CONFIRMED for req in response.requirements)
    assert len(response.project_brief.confirmed_scope) == 6
    assert "Fixed Budget" in response.project_brief.rendered_markdown
    assert "Existing domain ownership" in response.project_brief.rendered_markdown
    assert response.project_brief.deliverables == []


def test_confirmed_implementation_features_remain_deliverables_while_unverified_and_synthetic_never_do() -> None:
    """Shopping cart, admin dashboard, and payment integration remain deliverables without category hints."""
    requirements = [
        RequirementItem(
            id="req-budget-no-cat",
            title="Fixed Budget",
            description="Budget is one lakh rupees.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Our budget is one lakh rupees.",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-domain-no-cat",
            title="Existing domain ownership",
            description="Client already owns a registered domain.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="already owns a registered domain",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-registered-domain",
            title="Registered Domain Ownership",
            description="The client company already owns a registered domain for hosting.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Our company already owns a registered domain.",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-cart",
            title="Shopping Cart",
            description="Customers add chocolates to cart.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="add chocolates to cart",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-admin",
            title="Admin Dashboard",
            description="Admin dashboard to manage products and orders.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="admin dashboard to manage products and orders",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-payment",
            title="Payment Integration",
            description="Accept UPI and Razorpay payments.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="UPI and Razorpay",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-unclear",
            title="Premium Look",
            description="Unclear aesthetic requirement.",
            status=RequirementStatus.UNCLEAR,
            evidence_quote="premium look",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-gap-budget",
            title="Total project budget and pricing model",
            description="Synthetic missing dimension.",
            status=RequirementStatus.MISSING,
            evidence_quote=None,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
    ]

    deliverables = build_deliverables(requirements)
    assert [d.source_requirement_id for d in deliverables] == [
        "req-cart",
        "req-admin",
        "req-payment",
    ]
    assert not is_deliverable_eligible(requirements[0])
    assert not is_deliverable_eligible(requirements[1])
    assert not is_deliverable_eligible(requirements[2])
    assert not is_deliverable_eligible(requirements[6])
    assert not is_deliverable_eligible(requirements[7])


def test_out_of_current_scope_unclear_suppresses_question_while_ambiguous_future_phase_keeps_question() -> None:
    """Explicit out-of-scope future items omit questions, while ambiguous future items keep clarifying questions."""
    excluded_future = RequirementItem(
        id="req-ga",
        title="Google Analytics (Future Phase)",
        description="Optional future analytics integration excluded from current scope.",
        status=RequirementStatus.UNCLEAR,
        evidence_quote="We may consider adding Google Analytics in a future phase, but it is not part of the current scope.",
        evidence_status=EvidenceStatus.VERIFIED,
        evidence_note="Future-phase consideration explicitly excluded from the current project scope.",
    )
    ambiguous_future = RequirementItem(
        id="req-wa",
        title="WhatsApp Notifications",
        description="Tentative future notification integration.",
        status=RequirementStatus.UNCLEAR,
        evidence_quote="We may add WhatsApp notifications in a future phase.",
        evidence_status=EvidenceStatus.VERIFIED,
    )

    questions, _ = build_clarification_questions(
        [excluded_future, ambiguous_future],
        [
            ExtractedClarificationCandidate(
                id="cq-ga",
                question="Do you want Google Analytics integrated now?",
                target_item_id="req-ga",
                rationale="Clarify analytics.",
            ),
            ExtractedClarificationCandidate(
                id="cq-wa",
                question="Should WhatsApp notifications be included in Phase 1 or deferred?",
                target_item_id="req-wa",
                rationale="Clarify phase boundary.",
            ),
        ],
    )

    assert [q.target_item_id for q in questions] == ["req-wa"]


def test_negated_exclusion_and_owned_domain_excluded_from_deliverables() -> None:
    """Owned domain preconditions and explicit scope exclusions stay out of actionable deliverables."""
    raw_request = (
        "Build a portfolio website. The website does not require online payments. "
        "I already own a domain name. We may consider adding Google Analytics in a future phase, "
        "but it is not part of the current scope."
    )
    payload = ExtractedAnalysisPayload(
        requirements=[
            ExtractedRequirementCandidate(
                id="req-portfolio",
                title="Portfolio Showcase",
                description="Showcase design portfolio work.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="Build a portfolio website",
                category="functional_scope",
            ),
            ExtractedRequirementCandidate(
                id="req-domain",
                title="Existing Domain Ownership",
                description="Client already owns domain.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="I already own a domain name",
                category="infrastructure_hosting",
            ),
            ExtractedRequirementCandidate(
                id="req-no-pay",
                title="No Online Payments",
                description="Website does not require online payments.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="The website does not require online payments.",
                category="payments",
            ),
            ExtractedRequirementCandidate(
                id="req-ga",
                title="Google Analytics (Future Phase)",
                description="Deferred to a future phase and excluded from current scope.",
                proposed_status=RequirementStatus.UNCLEAR,
                evidence_quote="We may consider adding Google Analytics in a future phase, but it is not part of the current scope.",
                category="integrations",
            ),
        ],
        clarification_questions=[],
    )

    response = build_analysis_response(raw_request, payload)
    deliverable_source_ids = [d.source_requirement_id for d in response.project_brief.deliverables]
    assert deliverable_source_ids == ["req-portfolio"]
    assert "Existing Domain Ownership" in response.project_brief.rendered_markdown
    assert all("analytics" not in q.question.lower() for q in response.clarification_questions)


def test_deliverables_preserve_positive_features_with_incidental_negation_while_blocking_exclusions() -> None:
    """Bug 4 regression: positive deliverables mentioning incidental negation remain eligible, while capability exclusions do not."""
    requirements = [
        RequirementItem(
            id="del-tax",
            title="Optional Tax Handling",
            description="Digital goods not required to calculate physical weight.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Digital goods not required to calculate physical weight.",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="del-guest",
            title="Guest Checkout Flow",
            description="No shipping address required for e-books.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="no shipping needed for e-books",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="excl-pay",
            title="Online Payments",
            description="The website does not require online payments.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="The website does not require online payments.",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="excl-ship",
            title="No Physical Product Delivery",
            description="Physical delivery is excluded.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="no physical product delivery",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
    ]
    assert is_deliverable_eligible(requirements[0]) is True
    assert is_deliverable_eligible(requirements[1]) is True
    assert is_deliverable_eligible(requirements[2]) is False
    assert is_deliverable_eligible(requirements[3]) is False
    assert [d.source_requirement_id for d in build_deliverables(requirements)] == ["del-tax", "del-guest"]


def test_deliverable_eligibility_matches_capability_noun_domains_accurately() -> None:
    """Finding D: cross-domain incidental negation stays eligible while capability-matched exclusions are blocked."""
    digital_receipts = RequirementItem(
        id="del-receipts",
        title="Digital Payment Receipts",
        description="Digital goods have no shipping.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="Digital goods have no shipping.",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    checkout_scope_rule = RequirementItem(
        id="excl-checkout-scope",
        title="Checkout Scope Rule",
        description="Does not require online payments.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="Does not require online payments.",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    assert is_deliverable_eligible(digital_receipts) is True
    assert is_deliverable_eligible(checkout_scope_rule) is False
    assert [d.source_requirement_id for d in build_deliverables([digital_receipts, checkout_scope_rule])] == [
        "del-receipts"
    ]


def test_existing_infrastructure_and_capacity_constraints_excluded_while_buildable_features_remain() -> None:
    """Finding D: internal infra & initial capacity constraints stay out of deliverables while buildable infra & feature modules remain."""
    items = [
        RequirementItem(
            id="c-azure",
            title="Hosting Environment",
            description="Must run strictly on internal Azure Kubernetes infrastructure.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="runs strictly on our internal Azure Kubernetes infrastructure",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="c-cap",
            title="Initial Employee Capacity",
            description="The system must support 350 employees initially.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="It must initially support 350 employees",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="d-aws",
            title="Configure AWS Cloud Environment",
            description="Set up and configure AWS VPC, ECS, and RDS infrastructure.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="configure AWS VPC and ECS hosting",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="d-dir",
            title="Employee Directory Dashboard",
            description="Build an employee directory dashboard supporting up to 350 employees.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="employee directory dashboard for up to 350 employees",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
    ]
    assert is_deliverable_eligible(items[0], "infrastructure_hosting") is False
    assert is_deliverable_eligible(items[1], "functional_scope") is False
    assert is_deliverable_eligible(items[2], "infrastructure_hosting") is True
    assert is_deliverable_eligible(items[3], "functional_scope") is True

    brief = build_project_brief(items, {"c-azure": "infrastructure_hosting", "c-cap": "functional_scope"})
    assert len(brief.confirmed_scope) == 4
    assert [d.source_requirement_id for d in brief.deliverables] == ["d-aws", "d-dir"]


def test_evidence_items_exclusions_and_out_of_scope_respected_across_passages() -> None:
    """is_deliverable_eligible and question suppression inspect all evidence_items passages."""
    excluded_in_second_passage = RequirementItem(
        id="req-multi-excl",
        title="Checkout Rule",
        description="Store checkout constraint.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="Store checkout",
        evidence_status=EvidenceStatus.VERIFIED,
        evidence_items=[
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="Store checkout",
                start_offset=0,
                end_offset=14,
                verification_status=EvidenceStatus.VERIFIED,
            ),
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="does not require online payments",
                start_offset=20,
                end_offset=52,
                verification_status=EvidenceStatus.VERIFIED,
            ),
        ],
    )
    assert is_deliverable_eligible(excluded_in_second_passage) is False

    out_of_scope_second_passage = RequirementItem(
        id="req-multi-oos",
        title="Google Analytics",
        description="Analytics consideration.",
        status=RequirementStatus.UNCLEAR,
        evidence_quote="Google Analytics",
        evidence_status=EvidenceStatus.VERIFIED,
        evidence_items=[
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="Google Analytics",
                start_offset=0,
                end_offset=16,
                verification_status=EvidenceStatus.VERIFIED,
            ),
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="not part of the current scope",
                start_offset=20,
                end_offset=49,
                verification_status=EvidenceStatus.VERIFIED,
            ),
        ],
    )
    questions, _ = build_clarification_questions([out_of_scope_second_passage])
    assert questions == []


def test_l1_semantic_question_deduplication_across_candidates_and_suggestions() -> None:
    """Overlapping items in the same sub-facet emit one question while distinct sub-facets stay separate."""
    requirements = [
        RequirementItem(
            id="req-pay-unclear",
            title="Online Payment Options",
            description="Clarify which gateways to enable.",
            status=RequirementStatus.UNCLEAR,
            evidence_quote="online payment options",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-pay-missing",
            title="Payment Gateway",
            description="Payment provider not selected.",
            status=RequirementStatus.MISSING,
            evidence_quote=None,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="req-crm-missing",
            title="CRM Integration",
            description="CRM provider missing.",
            status=RequirementStatus.MISSING,
            evidence_quote=None,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="req-host-missing",
            title="Hosting Provider",
            description="Where to host the application.",
            status=RequirementStatus.MISSING,
            evidence_quote=None,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="req-dom-confirmed",
            title="Existing Domain Ownership",
            description="Client owns domain name.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="already own a domain name",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
    ]
    candidates = [
        ExtractedClarificationCandidate(
            id="q-1",
            question="Which payment gateway should checkout support?",
            target_item_id="req-pay-unclear",
        ),
        ExtractedClarificationCandidate(
            id="q-2",
            question="What payment gateways and methods do you want for checkout?",
            target_item_id="req-pay-missing",
        ),
    ]
    suggestions = {
        "req-pay-missing": (
            "Which payment methods and gateway should be supported (UPI, cards, or wallets)?",
            "Payment gateway affects checkout.",
        ),
        "req-crm-missing": (
            "Which third-party CRM services need integration?",
            "External CRM scope.",
        ),
        "req-host-missing": (
            "Where should the application be hosted?",
            "Hosting ownership.",
        ),
    }

    questions, _ = build_clarification_questions(
        requirements,
        candidates,
        suggested_questions=suggestions,
        category_by_id={
            "req-pay-unclear": "payments",
            "req-pay-missing": "payments",
            "req-crm-missing": "integrations",
            "req-host-missing": "infrastructure_hosting",
            "req-dom-confirmed": "infrastructure_hosting",
        },
    )

    targets = [q.target_item_id for q in questions]
    assert targets == ["req-pay-unclear", "req-crm-missing", "req-host-missing"]

    # Also test fallback-only semantic deduplication when suggestions cover a MISSING duplicate
    questions_fallback, _ = build_clarification_questions(
        requirements[:2],
        candidates[:1],
        suggested_questions={"req-pay-missing": suggestions["req-pay-missing"]},
        category_by_id={"req-pay-unclear": "payments", "req-pay-missing": "payments"},
    )
    assert [q.target_item_id for q in questions_fallback] == ["req-pay-unclear"]


def test_l1_suppresses_questions_already_answered_by_confirmed_subfacet_while_keeping_distinct_facets() -> None:
    """CONFIRMED sub-facet suppresses redundant MISSING questions without suppressing distinct sub-facets or verified UNCLEAR clauses."""
    requirements = [
        RequirementItem(
            id="req-bud-ok",
            title="Project Budget",
            description="Spend limit is ₹75,000.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Spend limit is ₹75,000",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-bud-miss",
            title="Total Budget",
            description="Budget is missing.",
            status=RequirementStatus.MISSING,
            evidence_quote=None,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="req-admin-ok",
            title="Admin Dashboard",
            description="Admin panel for store owner.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="admin dashboard",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-roles-miss",
            title="Customer Account Access",
            description="Customer accounts vs guest checkout unspecified.",
            status=RequirementStatus.MISSING,
            evidence_quote=None,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="req-pay-ok",
            title="UPI Checkout",
            description="Accept UPI.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="accept UPI",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-pay-tentative",
            title="Future PayPal Option",
            description="Maybe support PayPal later.",
            status=RequirementStatus.UNCLEAR,
            evidence_quote="maybe support PayPal later",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
    ]

    questions, _ = build_clarification_questions(
        requirements,
        [
            ExtractedClarificationCandidate(
                id="q-bud",
                question="What is your budget?",
                target_item_id="req-bud-miss",
            )
        ],
        category_by_id={
            "req-bud-ok": "budget",
            "req-bud-miss": "budget",
            "req-admin-ok": "users_roles",
            "req-roles-miss": "users_roles",
            "req-pay-ok": "payments",
            "req-pay-tentative": "payments",
        },
    )

    assert [q.target_item_id for q in questions] == ["req-roles-miss", "req-pay-tentative"]


def test_conflict_question_linking_and_contradicted_scope_exclusion_from_deliverables() -> None:
    """CONTRADICTION downgrades confirmed claims out of deliverables with bidirectional conflict/question links."""
    raw_request = (
        "Build a storefront. Shipping is free for all orders. "
        "Shipping costs ₹50 for orders below ₹2,000."
    )
    payload = ExtractedAnalysisPayload(
        requirements=[
            ExtractedRequirementCandidate(
                id="req-free",
                title="Free Shipping",
                description="Offer free shipping on all orders.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="Shipping is free for all orders.",
            ),
            ExtractedRequirementCandidate(
                id="req-fee",
                title="Shipping Fee Below ₹2,000",
                description="Charge ₹50 shipping under ₹2,000.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="Shipping costs ₹50 for orders below ₹2,000.",
            ),
        ],
        conflicts=[
            ExtractedConflictCandidate(
                id="conf-ship",
                title="Free Shipping vs. Order Fee",
                involved_requirement_ids=["req-free", "req-fee"],
                proposed_relationship=ConflictRelationship.CONTRADICTION,
                explanation="Free shipping for all orders contradicts the ₹50 under-₹2,000 fee.",
                evidence_passages=[
                    ExtractedConflictEvidenceCandidate(quote="Shipping is free for all orders."),
                    ExtractedConflictEvidenceCandidate(quote="Shipping costs ₹50 for orders below ₹2,000."),
                ],
                clarification_question="Should shipping be free on all orders, or ₹50 below ₹2,000?",
            )
        ],
    )

    response = build_analysis_response(raw_request, payload)

    assert len(response.conflicts) == 1
    conflict = response.conflicts[0]
    assert conflict.relationship == ConflictRelationship.CONTRADICTION
    assert conflict.linked_question_id is not None
    assert response.project_brief.deliverables == []
    assert response.project_brief.confirmed_scope == []

    q_by_id = {q.id: q for q in response.clarification_questions}
    assert conflict.linked_question_id in q_by_id
    linked_q = q_by_id[conflict.linked_question_id]
    assert linked_q.linked_conflict_id == conflict.conflict_id
    assert linked_q.target_status == RequirementStatus.UNCLEAR
    # Secondary downgraded half does not emit a noisy redundant fallback question
    assert len(response.clarification_questions) == 1


def test_conditional_overlap_question_exempted_from_confirmed_subfacet_suppression() -> None:
    """A verified conflict-review UNCLEAR question stays intact even when conditional rules stay CONFIRMED."""
    raw_request = (
        "Shipping is free for premium members. Shipping costs ₹50 below ₹2,000. "
        "Large appliances have an additional ₹100 handling charge."
    )
    requirements = [
        RequirementItem(
            id="req-prem",
            title="Premium Free Shipping",
            description="Free shipping for premium members.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Shipping is free for premium members.",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-fee",
            title="Small Order Shipping Fee",
            description="₹50 shipping below ₹2,000.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Shipping costs ₹50 below ₹2,000.",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-conflict-conf-1",
            title="Conflict Review: Conditional Shipping Interaction",
            description="Clarify how member exemption and appliance surcharge interact.",
            status=RequirementStatus.UNCLEAR,
            evidence_quote="Large appliances have an additional ₹100 handling charge.",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
    ]
    conflict = ConflictItem(
        conflict_id="conf-1",
        title="Conditional Shipping Interaction",
        involved_requirement_ids=["req-prem", "req-fee"],
        relationship=ConflictRelationship.CONDITIONAL_OVERLAP,
        explanation="Precedence between premium exemption and appliance handling surcharge is unstated.",
        evidence_items=[
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="Shipping is free for premium members.",
                start_offset=raw_request.index("Shipping is free for premium members."),
                end_offset=raw_request.index("Shipping is free for premium members.")
                + len("Shipping is free for premium members."),
                verification_status=EvidenceStatus.VERIFIED,
            ),
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="Large appliances have an additional ₹100 handling charge.",
                start_offset=raw_request.index("Large appliances have an additional ₹100 handling charge."),
                end_offset=raw_request.index("Large appliances have an additional ₹100 handling charge.")
                + len("Large appliances have an additional ₹100 handling charge."),
                verification_status=EvidenceStatus.VERIFIED,
            ),
        ],
        resolution_status=ConflictResolutionStatus.NEEDS_REVIEW,
    )

    questions, warnings = build_clarification_questions(
        requirements,
        conflicts=[conflict],
        conflict_target_by_id={"conf-1": "req-conflict-conf-1"},
        conflict_questions={
            "req-conflict-conf-1": (
                "Do premium members still pay the ₹100 large appliance handling charge?",
                conflict.explanation,
            )
        },
        category_by_id={
            "req-prem": "delivery_fulfillment",
            "req-fee": "delivery_fulfillment",
            "req-conflict-conf-1": "delivery_fulfillment",
        },
    )

    assert warnings == []
    assert len(questions) == 1
    assert questions[0].target_item_id == "req-conflict-conf-1"
    assert questions[0].linked_conflict_id == "conf-1"
