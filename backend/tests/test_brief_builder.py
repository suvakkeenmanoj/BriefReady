"""Unit tests for confirmed-only brief assembly, deliverables, and clarification links."""

from pydantic import ValidationError
import pytest

from app.schemas import (
    ClarificationQuestion,
    EvidenceStatus,
    ExtractedAnalysisPayload,
    ExtractedClarificationCandidate,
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
    """Round 2 models and outputs do not expose Round 3 impact scoring or conflict tracking."""
    assert "impact_level" not in ClarificationQuestion.model_fields
    assert "priority" not in ClarificationQuestion.model_fields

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
    assert "conflicts" not in dumped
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
