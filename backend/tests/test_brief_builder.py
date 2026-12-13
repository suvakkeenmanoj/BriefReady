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


def test_round3_features_respect_milestone_boundaries_and_m2_priority_contract() -> None:
    """ClarificationQuestion exposes M2 priority while M3 change_history stays absent and CONFIRMED items stay excluded."""
    assert "impact_level" in ClarificationQuestion.model_fields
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
    assert dumped["prioritized_decisions"] == []
    assert dumped["requirements"][0]["impact_level"] is None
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
        candidates=[
            ExtractedClarificationCandidate(
                id="cq-ordinary-ship",
                question="Which regions count as standard shipping zones?",
                target_item_id="req-conflict-conf-1",
                rationale="Ordinary candidate competing on the conflict target.",
            )
        ],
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
    assert (
        questions[0].question
        == "Do premium members still pay the ₹100 large appliance handling charge?"
    )

    # Also verify direct exemption at _is_answered_in_confirmed_state when subfacet IS in confirmed_subfacets
    pay_confirmed = RequirementItem(
        id="req-upi-ok",
        title="UPI Checkout",
        description="Accept UPI payments.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="accept UPI",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    pay_dup_missing = RequirementItem(
        id="req-pay-dup-ctrl",
        title="Payment Gateway",
        description="Payment gateway missing.",
        status=RequirementStatus.MISSING,
        evidence_quote=None,
        evidence_status=EvidenceStatus.NOT_APPLICABLE,
    )
    pay_conflict_item = RequirementItem(
        id="req-pay-conflict",
        title="Payment Gateway Conflict",
        description="Conflicting payment requirement.",
        status=RequirementStatus.UNCLEAR,
        evidence_quote=None,
        evidence_status=EvidenceStatus.UNSUPPORTED,
    )
    pay_conflict = ConflictItem(
        conflict_id="conf-pay-ex",
        title="Payment Conflict",
        involved_requirement_ids=["req-pay-conflict"],
        relationship=ConflictRelationship.CONTRADICTION,
        explanation="Conflicting payment rules.",
        evidence_items=[
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="Accept online UPI payments only.",
                start_offset=0,
                end_offset=32,
                verification_status=EvidenceStatus.VERIFIED,
            ),
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="Do not accept any online payments.",
                start_offset=33,
                end_offset=67,
                verification_status=EvidenceStatus.VERIFIED,
            ),
        ],
        resolution_status=ConflictResolutionStatus.UNRESOLVED,
    )
    pay_questions, pay_warnings = build_clarification_questions(
        [pay_confirmed, pay_dup_missing, pay_conflict_item],
        conflicts=[pay_conflict],
        conflict_target_by_id={"conf-pay-ex": "req-pay-conflict"},
        conflict_questions={
            "req-pay-conflict": (
                "Which payment gateway rule should apply?",
                pay_conflict.explanation,
            )
        },
        category_by_id={
            "req-upi-ok": "payments",
            "req-pay-dup-ctrl": "payments",
            "req-pay-conflict": "payments",
        },
    )
    assert pay_warnings == []
    assert [q.target_item_id for q in pay_questions] == ["req-pay-conflict"]
    assert pay_questions[0].linked_conflict_id == "conf-pay-ex"
    assert pay_questions[0].question == "Which payment gateway rule should apply?"


def test_distinct_hosting_payment_and_delivery_subdecision_questions_not_deduplicated() -> None:
    """Major #1: distinct sub-decisions within hosting, payments, and delivery are kept; paraphrased duplicates recover distinct suggestions."""
    # Pair 1: infrastructure_hosting distinct sub-decisions (provider vs ownership vs CI/CD & SSL)
    hosting_reqs = [
        RequirementItem(
            id="req-host-prov",
            title="Hosting Provider",
            description="Where should we host the app?",
            status=RequirementStatus.MISSING,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="req-deploy-own",
            title="Deployment Ownership",
            description="Who owns deployment?",
            status=RequirementStatus.MISSING,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="req-cicd-ssl",
            title="CI/CD and SSL",
            description="CI/CD pipelines and SSL setup.",
            status=RequirementStatus.MISSING,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
    ]
    hosting_candidates = [
        ExtractedClarificationCandidate(
            id="q-h1",
            question="Where should we host?",
            target_item_id="req-host-prov",
        ),
        ExtractedClarificationCandidate(
            id="q-h2",
            question="Who owns deployment?",
            target_item_id="req-deploy-own",
        ),
        ExtractedClarificationCandidate(
            id="q-h3",
            question="Do we need CI/CD or SSL configuration?",
            target_item_id="req-cicd-ssl",
        ),
    ]
    hosting_cats = {req.id: "infrastructure_hosting" for req in hosting_reqs}
    hosting_qs, hosting_warnings = build_clarification_questions(
        hosting_reqs,
        hosting_candidates,
        category_by_id=hosting_cats,
    )
    assert hosting_warnings == []
    assert [q.target_item_id for q in hosting_qs] == [
        "req-host-prov",
        "req-deploy-own",
        "req-cicd-ssl",
    ]

    # Pair 2: paraphrased duplicate candidate hits L520-526 and recovers distinct completeness fallback in Loop 2
    recovery_qs, recovery_warnings = build_clarification_questions(
        hosting_reqs[:2],
        candidates=[
            ExtractedClarificationCandidate(
                id="q-host-1",
                question="Where should we host?",
                target_item_id="req-host-prov",
            ),
            ExtractedClarificationCandidate(
                id="q-host-dup-paraphrase",
                question="Which cloud server should host the app?",
                target_item_id="req-deploy-own",
            ),
        ],
        suggested_questions={
            "req-deploy-own": (
                "Who owns deployment and CI/CD?",
                "Deployment responsibility and pipeline ownership must be assigned.",
            )
        },
        category_by_id={
            "req-host-prov": "infrastructure_hosting",
            "req-deploy-own": "infrastructure_hosting",
        },
    )
    assert recovery_warnings == []
    assert [q.target_item_id for q in recovery_qs] == ["req-host-prov", "req-deploy-own"]
    assert recovery_qs[1].question == "Who owns deployment and CI/CD?"

    # Pair 3: payments distinct sub-decisions + true payment-methods duplicate deduplication
    pay_reqs = [
        RequirementItem(
            id="req-pay-gw",
            title="Payment Gateway",
            description="Select checkout payment gateway.",
            status=RequirementStatus.MISSING,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="req-pay-ref",
            title="Refund Policy",
            description="Order refund and cancellation policy.",
            status=RequirementStatus.MISSING,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="req-pay-tax",
            title="Tax & Invoicing",
            description="GST and customer invoices.",
            status=RequirementStatus.MISSING,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="req-pay-dup",
            title="Checkout Payment Methods",
            description="Payment methods at checkout.",
            status=RequirementStatus.MISSING,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
    ]
    pay_candidates = [
        ExtractedClarificationCandidate(
            id="q-p1",
            question="Which payment gateway should checkout support?",
            target_item_id="req-pay-gw",
        ),
        ExtractedClarificationCandidate(
            id="q-p2",
            question="What refund policy applies to orders?",
            target_item_id="req-pay-ref",
        ),
        ExtractedClarificationCandidate(
            id="q-p3",
            question="What tax and invoicing rules apply?",
            target_item_id="req-pay-tax",
        ),
        ExtractedClarificationCandidate(
            id="q-p4",
            question="What payment gateway and methods do you want for checkout?",
            target_item_id="req-pay-dup",
        ),
    ]
    pay_qs, pay_warnings = build_clarification_questions(
        pay_reqs,
        pay_candidates,
        category_by_id={req.id: "payments" for req in pay_reqs},
    )
    assert pay_warnings == []
    assert [q.target_item_id for q in pay_qs] == ["req-pay-gw", "req-pay-ref", "req-pay-tax"]

    # Pair 4: delivery_fulfillment distinct sub-decisions (zones vs charges vs courier partners)
    del_reqs = [
        RequirementItem(
            id="req-del-zone",
            title="Shipping Zones",
            description="Regions where orders ship.",
            status=RequirementStatus.MISSING,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="req-del-fee",
            title="Delivery Charges",
            description="Shipping charge rules.",
            status=RequirementStatus.MISSING,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="req-del-courier",
            title="Courier Partners",
            description="External courier carrier integration.",
            status=RequirementStatus.MISSING,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
    ]
    del_candidates = [
        ExtractedClarificationCandidate(
            id="q-d1",
            question="Which shipping zones do you support?",
            target_item_id="req-del-zone",
        ),
        ExtractedClarificationCandidate(
            id="q-d2",
            question="What are the delivery charges?",
            target_item_id="req-del-fee",
        ),
        ExtractedClarificationCandidate(
            id="q-d3",
            question="Which courier partners should we integrate?",
            target_item_id="req-del-courier",
        ),
    ]
    del_qs, del_warnings = build_clarification_questions(
        del_reqs,
        del_candidates,
        category_by_id={req.id: "delivery_fulfillment" for req in del_reqs},
    )
    assert del_warnings == []
    assert [q.target_item_id for q in del_qs] == [
        "req-del-zone",
        "req-del-fee",
        "req-del-courier",
    ]


def test_conflict_target_reservation_preserves_conflict_prompt_over_ordinary_candidate() -> None:
    """Major #3: conflict-targeted requirements reject competing ordinary candidates and generic suggestions."""
    reqs = [
        RequirementItem(
            id="req-free",
            title="Free Shipping",
            description="Contradicts ₹50 shipping fee.",
            status=RequirementStatus.UNCLEAR,
            evidence_quote="Shipping is free for all orders.",
            evidence_status=EvidenceStatus.VERIFIED,
            evidence_note="Downgraded from CONFIRMED due to unresolved conflict (conf-ship).",
        ),
        RequirementItem(
            id="req-colors",
            title="Brand Colors",
            description="Color palette is missing.",
            status=RequirementStatus.MISSING,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
    ]
    conflict = ConflictItem(
        conflict_id="conf-ship",
        title="Free Shipping vs. Order Fee",
        involved_requirement_ids=["req-free"],
        relationship=ConflictRelationship.CONTRADICTION,
        explanation="Free shipping contradicts charging ₹50 under ₹2,000.",
        evidence_items=[
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="Shipping is free for all orders.",
                start_offset=0,
                end_offset=32,
                verification_status=EvidenceStatus.VERIFIED,
            ),
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="Shipping costs ₹50 for orders below ₹2,000.",
                start_offset=33,
                end_offset=76,
                verification_status=EvidenceStatus.VERIFIED,
            ),
        ],
        resolution_status=ConflictResolutionStatus.UNRESOLVED,
    )
    candidates = [
        ExtractedClarificationCandidate(
            id="cq-ordinary-free",
            question="Which destinations qualify for free shipping?",
            target_item_id="req-free",
            rationale="Ordinary non-conflict candidate.",
        ),
        ExtractedClarificationCandidate(
            id="cq-colors",
            question="Which brand colors do you prefer?",
            target_item_id="req-colors",
        ),
    ]

    qs_explicit, warnings = build_clarification_questions(
        reqs,
        candidates=candidates,
        conflicts=[conflict],
        conflict_target_by_id={"conf-ship": "req-free"},
        conflict_questions={
            "req-free": (
                "Should shipping be free on all orders, or ₹50 below ₹2,000?",
                conflict.explanation,
            )
        },
        suggested_questions={
            "req-free": (
                "Generic delivery zones suggestion?",
                "Non-conflict fallback should lose to conflict prompt.",
            )
        },
    )
    assert warnings == []
    by_target = {q.target_item_id: q for q in qs_explicit}
    assert set(by_target.keys()) == {"req-free", "req-colors"}
    assert (
        by_target["req-free"].question
        == "Should shipping be free on all orders, or ₹50 below ₹2,000?"
    )
    assert by_target["req-free"].linked_conflict_id == "conf-ship"
    assert by_target["req-colors"].question == "Which brand colors do you prefer?"
    assert by_target["req-colors"].linked_conflict_id is None

    # Direct caller subcase: conflict_questions=None still beats generic suggested_questions on a conflict target
    qs_fallback, fallback_warnings = build_clarification_questions(
        reqs,
        candidates=candidates,
        conflicts=[conflict],
        conflict_target_by_id={"conf-ship": "req-free"},
        conflict_questions=None,
        suggested_questions={
            "req-free": (
                "Generic delivery zones suggestion?",
                "Should never override deterministic conflict prompt.",
            )
        },
    )
    assert fallback_warnings == []
    by_target_fb = {q.target_item_id: q for q in qs_fallback}
    assert (
        by_target_fb["req-free"].question
        == "How should conflicting requirements for 'Free Shipping vs. Order Fee' be resolved?"
    )
    assert by_target_fb["req-free"].linked_conflict_id == "conf-ship"
    assert by_target_fb["req-colors"].linked_conflict_id is None


def test_confirmed_subfacet_keeps_distinct_missing_and_unsupported_subdecisions() -> None:
    """Major #2 & Wave B handoff: confirmed subfacets keep unconfirmed sub-decisions/providers while suppressing duplicates."""
    reqs = [
        RequirementItem(
            id="req-pay-upi",
            title="UPI Checkout",
            description="Accept UPI.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="accept UPI",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-pay-refund-unsup",
            title="30-Day Refund Window",
            description="Refund window claim.",
            status=RequirementStatus.UNCLEAR,
            evidence_quote=None,
            evidence_status=EvidenceStatus.UNSUPPORTED,
        ),
        RequirementItem(
            id="req-pay-stripe-unsup",
            title="Stripe Integration",
            description="Integrate Stripe checkout.",
            status=RequirementStatus.UNCLEAR,
            evidence_quote=None,
            evidence_status=EvidenceStatus.UNSUPPORTED,
        ),
        RequirementItem(
            id="req-pay-tax-miss",
            title="Tax & GST Rules",
            description="Tax and GST invoicing rules unspecified.",
            status=RequirementStatus.MISSING,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="req-pay-methods-dup",
            title="Payment Methods",
            description="Select payment methods.",
            status=RequirementStatus.MISSING,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="req-pay-upi-dup",
            title="UPI Support",
            description="Clarify UPI support.",
            status=RequirementStatus.UNCLEAR,
            evidence_quote=None,
            evidence_status=EvidenceStatus.UNSUPPORTED,
        ),
        RequirementItem(
            id="req-host-railway",
            title="Railway Hosting",
            description="Deploy on Railway.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Deploy on Railway",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-host-ops-miss",
            title="CI/CD & Deployment Ownership",
            description="Clarify CI/CD and deployment ownership.",
            status=RequirementStatus.MISSING,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="req-host-dup",
            title="Hosting Provider",
            description="Where to host the application.",
            status=RequirementStatus.MISSING,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="req-del-conf",
            title="Nationwide Shipping Rate",
            description="Nationwide shipping costs ₹50.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Nationwide shipping costs ₹50",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-del-courier-miss",
            title="Courier Partners",
            description="Which courier partners to integrate.",
            status=RequirementStatus.MISSING,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="req-del-fee-dup",
            title="Shipping Fee",
            description="Shipping fee amount.",
            status=RequirementStatus.MISSING,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="req-bud-conf",
            title="Project Budget",
            description="Total budget is ₹75,000.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Total budget is ₹75,000",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-bud-struct-miss",
            title="Pricing Structure & Milestone Retainer",
            description="Clarify pricing structure and retainer installments.",
            status=RequirementStatus.MISSING,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="req-bud-dup",
            title="Total Budget",
            description="Budget is missing.",
            status=RequirementStatus.MISSING,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="req-time-conf",
            title="Launch Timeline",
            description="Launch within 6 weeks.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Launch within 6 weeks",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-time-ms-miss",
            title="Release Milestones & Cadence",
            description="Define interim milestones and release cadence.",
            status=RequirementStatus.MISSING,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="req-time-dup",
            title="Target Launch Date",
            description="Target launch date.",
            status=RequirementStatus.MISSING,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="req-roles-conf",
            title="Admin & Customer Accounts",
            description="Admin dashboard and customer accounts.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="admin dashboard and customer accounts",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-roles-rbac-miss",
            title="Granular Permissions & RBAC",
            description="Clarify granular permissions and approval hierarchy.",
            status=RequirementStatus.MISSING,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
    ]
    cats = {
        "req-pay-upi": "payments",
        "req-pay-refund-unsup": "payments",
        "req-pay-stripe-unsup": "payments",
        "req-pay-tax-miss": "payments",
        "req-pay-methods-dup": "payments",
        "req-pay-upi-dup": "payments",
        "req-host-railway": "infrastructure_hosting",
        "req-host-ops-miss": "infrastructure_hosting",
        "req-host-dup": "infrastructure_hosting",
        "req-del-conf": "delivery_fulfillment",
        "req-del-courier-miss": "delivery_fulfillment",
        "req-del-fee-dup": "delivery_fulfillment",
        "req-bud-conf": "budget",
        "req-bud-struct-miss": "budget",
        "req-bud-dup": "budget",
        "req-time-conf": "timeline_constraints",
        "req-time-ms-miss": "timeline_constraints",
        "req-time-dup": "timeline_constraints",
        "req-roles-conf": "users_roles",
        "req-roles-rbac-miss": "users_roles",
    }

    qs, warnings = build_clarification_questions(reqs, category_by_id=cats)
    assert warnings == []
    assert [q.target_item_id for q in qs] == [
        "req-pay-refund-unsup",
        "req-pay-stripe-unsup",
        "req-pay-tax-miss",
        "req-host-ops-miss",
        "req-del-courier-miss",
        "req-bud-struct-miss",
        "req-time-ms-miss",
        "req-roles-rbac-miss",
    ]

    # Confirmed Cash on Delivery canonicalizes cleanly with duplicate UNSUPPORTED COD Support;
    # budget-tagged milestone payment terms stay protected even alongside confirmed UPI + confirmed budget
    cod_reqs = [
        RequirementItem(
            id="req-cod-ok",
            title="Cash on Delivery",
            description="Accept Cash on Delivery.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="accept cash on delivery",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-cod-dup",
            title="COD Support",
            description="Support COD payments.",
            status=RequirementStatus.UNCLEAR,
            evidence_quote=None,
            evidence_status=EvidenceStatus.UNSUPPORTED,
        ),
        RequirementItem(
            id="req-bud-ok-2",
            title="Project Budget",
            description="Total budget is ₹75,000.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Total budget is ₹75,000",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-bud-terms-miss",
            title="Commercial Payment Terms",
            description="Clarify pricing structure and milestone payment schedule.",
            status=RequirementStatus.MISSING,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
    ]
    cod_qs, _ = build_clarification_questions(
        cod_reqs,
        category_by_id={
            "req-cod-ok": "payments",
            "req-cod-dup": "payments",
            "req-bud-ok-2": "budget",
            "req-bud-terms-miss": "budget",
        },
    )
    assert [q.target_item_id for q in cod_qs] == ["req-bud-terms-miss"]


def test_capability_scoped_exclusion_retains_unrelated_deliverable_while_blocking_excluded_capability() -> None:
    """Major #4: OUT_OF_CURRENT_SCOPE_RE removes named/anaphoric excluded capabilities without dropping unrelated deliverables."""

    def _ev(quote: str, offset: int = 0) -> EvidenceItem:
        return EvidenceItem(
            source_id=EvidenceSourceId.ORIGINAL_REQUEST,
            quote=quote,
            start_offset=offset,
            end_offset=offset + len(quote),
            verification_status=EvidenceStatus.VERIFIED,
        )

    req_sheet = RequirementItem(
        id="req-sheet",
        title="Spreadsheet Export",
        description="Include spreadsheet export.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="Include spreadsheet export",
        evidence_status=EvidenceStatus.VERIFIED,
        evidence_items=[
            _ev("Include spreadsheet export", 0),
            _ev("PDF export is not part of the current scope.", 40),
        ],
    )
    req_sheet_unclear = RequirementItem(
        id="req-sheet-unclear",
        title="Spreadsheet Columns",
        description="Clarify columns to export in spreadsheet.",
        status=RequirementStatus.UNCLEAR,
        evidence_quote="spreadsheet columns",
        evidence_status=EvidenceStatus.VERIFIED,
        evidence_items=[
            _ev("spreadsheet columns", 0),
            _ev("PDF export is not part of the current scope.", 30),
        ],
    )
    req_sheet_multiclause = RequirementItem(
        id="req-sheet-multiclause",
        title="Spreadsheet Export",
        description="Include spreadsheet export.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="Include spreadsheet export",
        evidence_status=EvidenceStatus.VERIFIED,
        evidence_items=[
            _ev("Include spreadsheet export", 0),
            _ev("We consider PDF export. This feature is not part of the current scope.", 40),
        ],
    )
    req_pdf_orders = RequirementItem(
        id="req-pdf-orders",
        title="PDF Export",
        description="Generate PDF export.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="PDF export for orders is not part of the current scope.",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    req_csv = RequirementItem(
        id="req-csv",
        title="CSV File Download",
        description="Download CSV.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="PDF and CSV export are not part of the current scope.",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    req_and_anaphora = RequirementItem(
        id="req-and-anaphora",
        title="Google Analytics",
        description="Track analytics.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="We may consider Google Analytics later, and it is not part of the current scope.",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    req_this_feature = RequirementItem(
        id="req-this-feature",
        title="Google Analytics",
        description="Track analytics.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="We may consider Google Analytics. This feature is not part of the current scope.",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    req_export_func = RequirementItem(
        id="req-export-func",
        title="Spreadsheet Export",
        description="Include export.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="Export functionality is not part of the current scope.",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    req_pron = RequirementItem(
        id="req-pron",
        title="Google Analytics",
        description="Analytics.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="We may consider Google Analytics later, but it is not part of the current scope.",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    req_ambiguous_foreign = RequirementItem(
        id="req-ambig-foreign",
        title="Spreadsheet Export",
        description="Include spreadsheet export.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="Include spreadsheet export",
        evidence_status=EvidenceStatus.VERIFIED,
        evidence_items=[
            _ev("Include spreadsheet export", 0),
            _ev("Legacy accounting ledger exports are not part of the current scope.", 40),
        ],
    )

    assert is_deliverable_eligible(req_sheet) is True
    assert is_deliverable_eligible(req_sheet_multiclause) is True
    assert is_deliverable_eligible(req_ambiguous_foreign) is True
    assert is_deliverable_eligible(req_pdf_orders) is False
    assert is_deliverable_eligible(req_csv) is False
    assert is_deliverable_eligible(req_and_anaphora) is False
    assert is_deliverable_eligible(req_this_feature) is False
    assert is_deliverable_eligible(req_export_func) is False
    assert is_deliverable_eligible(req_pron) is False

    brief = build_project_brief(
        [req_sheet, req_pdf_orders, req_csv, req_and_anaphora, req_this_feature, req_export_func, req_pron]
    )
    assert [d.source_requirement_id for d in brief.deliverables] == ["req-sheet"]

    qs_sheet, _ = build_clarification_questions([req_sheet_unclear])
    assert [q.target_item_id for q in qs_sheet] == ["req-sheet-unclear"]


def test_wave2_denied_provider_and_deposit_schedule_question_consistency() -> None:
    """Wave 2 cross-component parity: brief_builder enforces same denied-provider and granular budget rules."""
    pay_reqs = [
        RequirementItem(
            id="r-pay",
            title="Checkout Payments",
            description="Accept UPI.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Accept UPI. Do not use Stripe in the prototype",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="m-stripe",
            title="Stripe Integration",
            description="Clarify Stripe support for production checkout.",
            status=RequirementStatus.MISSING,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="m-dup-upi",
            title="UPI Payment Support",
            description="Confirm UPI support.",
            status=RequirementStatus.MISSING,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
    ]
    pay_qs, _ = build_clarification_questions(
        pay_reqs,
        category_by_id={r.id: "payments" for r in pay_reqs},
    )
    assert [q.target_item_id for q in pay_qs] == ["m-stripe"]

    bud_reqs = [
        RequirementItem(
            id="r-bud",
            title="Budget and Deposit",
            description="Budget is $10,000 with a 50% deposit before work starts.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Budget is $10,000 with a 50% deposit before work starts",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="m-dep",
            title="Upfront Deposit",
            description="Confirm upfront deposit percentage.",
            status=RequirementStatus.MISSING,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="m-ms",
            title="Milestone Payment Schedule",
            description="Define milestone payment schedule.",
            status=RequirementStatus.MISSING,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="m-retainer",
            title="Monthly Retainer",
            description="Confirm monthly retainer.",
            status=RequirementStatus.MISSING,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="m-model",
            title="Pricing Model",
            description="Fixed-price vs time and materials pricing model.",
            status=RequirementStatus.MISSING,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="m-inv",
            title="Invoicing Schedule",
            description="Define invoicing schedule.",
            status=RequirementStatus.MISSING,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
    ]
    bud_qs, _ = build_clarification_questions(
        bud_reqs,
        category_by_id={r.id: "budget" for r in bud_reqs},
    )
    assert [q.target_item_id for q in bud_qs] == ["m-ms", "m-retainer", "m-model", "m-inv"]


def test_build_analysis_response_ranks_unresolved_decisions_and_preserves_confirmed_deliverables() -> None:
    """build_analysis_response() integrates M2 prioritization while excluding confirmed items from ranking."""
    request = (
        "Build a healthcare clinic portal with modern visual buttons. "
        "Patients must be able to book appointments online."
    )
    payload = ExtractedAnalysisPayload(
        requirements=[
            ExtractedRequirementCandidate(
                id="req-book",
                title="Online appointment booking",
                description="Patients book clinic appointments online.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="book appointments online",
                category="functional_scope",
            ),
            ExtractedRequirementCandidate(
                id="req-style",
                title="Visual button styling",
                description="Modern button colours and typography preference.",
                proposed_status=RequirementStatus.UNCLEAR,
                evidence_quote="modern visual buttons",
                category="design_ux",
            ),
            ExtractedRequirementCandidate(
                id="req-hipaa",
                title="Patient HIPAA retention rules",
                description="Specify patient privacy and retention policy.",
                proposed_status=RequirementStatus.MISSING,
                evidence_quote=None,
                category="security_privacy",
            ),
        ],
        clarification_questions=[
            ExtractedClarificationCandidate(
                id="q-style",
                question="What button colours do you prefer?",
                target_item_id="req-style",
            ),
            ExtractedClarificationCandidate(
                id="q-hipaa",
                question="What HIPAA consent and retention rules must be enforced?",
                target_item_id="req-hipaa",
            ),
        ],
    )
    response = build_analysis_response(request, payload)
    by_req = {d.related_requirement_id: d for d in response.prioritized_decisions}
    assert "req-book" not in by_req
    assert by_req["req-hipaa"].priority.value == "HIGH"
    assert by_req["req-style"].priority.value == "LOW"
    assert [q.target_item_id for q in response.clarification_questions] == ["req-hipaa", "req-style"]
    assert [d.source_requirement_id for d in response.project_brief.deliverables] == ["req-book"]


def test_developer_owned_items_excluded_from_client_questions_while_tracked_for_developers() -> None:
    """Wave 2: Developer-owned MISSING items stay tracked in requirements/priorities/brief notes without becoming client questions."""
    from app.schemas import DecisionOwner

    raw_request = "Build an online shop for artisan mugs with shopping cart and checkout."
    payload = ExtractedAnalysisPayload(
        requirements=[
            ExtractedRequirementCandidate(
                id="req-cart",
                title="Shopping cart and checkout",
                description="Online cart and checkout workflow.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="shopping cart and checkout",
                category="functional_scope",
            ),
            ExtractedRequirementCandidate(
                id="req-db",
                title="Database Selection",
                description="Choose PostgreSQL or MySQL schema architecture.",
                proposed_status=RequirementStatus.MISSING,
                evidence_quote=None,
            ),
            ExtractedRequirementCandidate(
                id="req-api",
                title="Internal API Architecture",
                description="Select internal REST vs GraphQL endpoint architecture.",
                proposed_status=RequirementStatus.MISSING,
                evidence_quote=None,
            ),
            ExtractedRequirementCandidate(
                id="req-pay",
                title="Payment Methods",
                description="Accepted checkout payment methods not specified.",
                proposed_status=RequirementStatus.MISSING,
                evidence_quote=None,
                category="payments",
            ),
            ExtractedRequirementCandidate(
                id="req-del",
                title="Delivery Location",
                description="Delivery areas and zones are unspecified.",
                proposed_status=RequirementStatus.MISSING,
                evidence_quote=None,
                category="delivery_fulfillment",
            ),
        ],
        clarification_questions=[
            ExtractedClarificationCandidate(
                id="q-db",
                question="Which database technology and hosting architecture do you prefer?",
                target_item_id="req-db",
            ),
            ExtractedClarificationCandidate(
                id="q-vague-pay",
                question="What specific scope, constraints, or acceptance details are expected for 'Payment Methods'?",
                target_item_id="req-pay",
            ),
            ExtractedClarificationCandidate(
                id="q-speculative-del",
                question="Should orders use blockchain drone delivery tracking?",
                target_item_id="req-del",
            ),
        ],
    )

    response = build_analysis_response(raw_request, payload)
    by_req = {req.id: req for req in response.requirements}

    assert by_req["req-db"].status == RequirementStatus.MISSING
    assert by_req["req-db"].decision_owner == DecisionOwner.DEVELOPER
    assert by_req["req-api"].status == RequirementStatus.MISSING
    assert by_req["req-api"].decision_owner == DecisionOwner.DEVELOPER
    assert by_req["req-pay"].decision_owner == DecisionOwner.CLIENT
    assert by_req["req-del"].decision_owner == DecisionOwner.CLIENT

    # Developer-owned items stay tracked in prioritized_decisions and rendered brief developer notes.
    prio_by_req = {d.related_requirement_id: d for d in response.prioritized_decisions}
    assert prio_by_req["req-db"].decision_owner == DecisionOwner.DEVELOPER
    assert prio_by_req["req-db"].linked_question_id is None
    assert prio_by_req["req-api"].decision_owner == DecisionOwner.DEVELOPER
    assert "## Developer Implementation Notes" in response.project_brief.rendered_markdown
    assert "Database Selection" in response.project_brief.rendered_markdown
    assert "Internal API Architecture" in response.project_brief.rendered_markdown

    # Client clarification questions must omit developer gaps AND replace rejected poor questions.
    q_by_target = {q.target_item_id: q for q in response.clarification_questions}
    assert "req-db" not in q_by_target
    assert "req-api" not in q_by_target
    assert "req-pay" in q_by_target
    assert "req-del" in q_by_target
    assert "what specific scope" not in q_by_target["req-pay"].question.lower()
    assert "blockchain" not in q_by_target["req-del"].question.lower()
    assert "deliver" in q_by_target["req-del"].question.lower()


def test_chocolate_brand_subfacets_emit_client_friendly_clarification_questions() -> None:
    """Wave 2 + Wave 1: Client A Chocolate subfacets emit client-friendly questions tailored to simplicity, aesthetic, and chocolate brand."""
    raw_request = (
        "Build a storefront for Client A Chocolates. "
        "The website should work properly on mobile phones and desktops. "
        "We want a simple, attractive design that reflects our chocolate brand."
    )
    payload = ExtractedAnalysisPayload(
        requirements=[
            ExtractedRequirementCandidate(
                id="req-design",
                title="Responsive Design and Brand Aesthetic",
                description="Responsive site with simple attractive chocolate brand aesthetic.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote=(
                    "The website should work properly on mobile phones and desktops. "
                    "We want a simple, attractive design that reflects our chocolate brand."
                ),
                category="design_ux",
            )
        ],
        clarification_questions=[],
    )

    response = build_analysis_response(raw_request, payload)
    by_sub = {req.subfacet_key: req for req in response.requirements if req.subfacet_key}
    assert by_sub["responsive_support"].status == RequirementStatus.CONFIRMED
    assert by_sub["design_simplicity"].status == RequirementStatus.UNCLEAR
    assert by_sub["visual_aesthetic"].status == RequirementStatus.UNCLEAR
    assert by_sub["brand_guidelines"].status == RequirementStatus.UNCLEAR

    q_by_target = {q.target_item_id: q.question for q in response.clarification_questions}
    for key in ("design_simplicity", "visual_aesthetic", "brand_guidelines"):
        req_id = by_sub[key].id
        assert req_id in q_by_target
        assert "what specific scope" not in q_by_target[req_id].lower()
    assert "simple" in q_by_target[by_sub["design_simplicity"].id].lower()
    assert "websites" in q_by_target[by_sub["visual_aesthetic"].id].lower()
    assert "chocolate brand" in q_by_target[by_sub["brand_guidelines"].id].lower()


def test_generated_brief_includes_client_clarification_questions_and_excludes_developer_or_deferred() -> None:
    """ProjectBrief Markdown renders Client Clarification Questions with severity while excluding DEVELOPER/deferred items."""
    raw_request = (
        "Build an online store for Madeline Chocolates to showcase dark truffles. "
        "Customers should confirm payments later, and shipping-provider integration is deferred to a future phase."
    )
    payload = ExtractedAnalysisPayload(
        requirements=[
            ExtractedRequirementCandidate(
                id="req-catalog",
                title="Artisan Chocolate Catalog",
                description="Display curated chocolate box listings.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="showcase dark truffles",
                category="functional_scope",
            ),
            ExtractedRequirementCandidate(
                id="req-ship-future",
                title="Shipping-provider integration",
                description="Automated courier API integration deferred out of Phase 1.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="shipping-provider integration is deferred to a future phase.",
                category="integrations",
            ),
            ExtractedRequirementCandidate(
                id="req-db-arch",
                title="Database Engine Selection",
                description="Select database architecture and internal ORM indexing.",
                proposed_status=RequirementStatus.MISSING,
                evidence_quote=None,
            ),
            ExtractedRequirementCandidate(
                id="req-pay",
                title="Checkout Payment Methods",
                description="Accepted payment methods not finalized.",
                proposed_status=RequirementStatus.MISSING,
                evidence_quote=None,
                category="payments",
            ),
        ],
        clarification_questions=[],
    )

    response = build_analysis_response(raw_request, payload)
    md = response.project_brief.rendered_markdown

    assert "## Client Clarification Questions" in md
    assert "Checkout Payment Methods" in md
    assert "[High severity]" in md
    assert "Which payment methods should customers be able to use" in md

    # Developer implementation choice stays in Developer Implementation Notes, never Client Clarification Questions
    assert "## Developer Implementation Notes" in md
    assert "Database Engine Selection" in md
    questions_section = md.split("## Client Clarification Questions", 1)[1].split("## Developer Implementation Notes", 1)[0]
    assert "Database Engine Selection" not in questions_section
    assert "database" not in questions_section.lower()

    # Future-phase deferral stays as a scope note, not a client clarification question or deliverable
    assert "## Future-Phase Scope Notes" in md
    assert "Shipping-provider integration" in md
    assert "Shipping-provider integration" not in questions_section
    assert all(d.title != "Shipping-provider integration" for d in response.project_brief.deliverables)

    # Confirming remaining decisions removes them from Client Clarification Questions
    settled_only = build_project_brief(
        [
            RequirementItem(
                id="req-catalog",
                title="Artisan Chocolate Catalog",
                description="Display curated chocolate box listings.",
                status=RequirementStatus.CONFIRMED,
                evidence_quote="showcase dark truffles",
                evidence_status=EvidenceStatus.VERIFIED,
            )
        ],
        clarification_questions=response.clarification_questions,
    )
    assert "## Client Clarification Questions" in settled_only.rendered_markdown
    assert "- None." in settled_only.rendered_markdown.split("## Client Clarification Questions", 1)[1]


def test_system_performance_usability_preserved_and_canonical_brief_sections_stay_consistent() -> None:
    """Issues 1, 2, 3, 4: Combine 'System performance and usability' intact, reject GDPR/DPDP boilerplate on internal ops, and sync canonical ProjectBrief fields."""
    from app.schemas import DecisionOwner, RequirementChangeStatus

    original_request = (
        "Build FactoryFlow, an internal manufacturing operations portal for plant supervisors "
        "and operators to track work orders and machine downtime. System performance and usability "
        "are important. Predictive OEE analytics is scheduled for Phase 2."
    )
    perf_quote = "System performance and usability are important."
    perf_start = original_request.index(perf_quote)
    perf_end = perf_start + len(perf_quote)

    payload = ExtractedAnalysisPayload(
        requirements=[
            ExtractedRequirementCandidate(
                id="req-work-orders",
                title="Work Order & Downtime Tracking",
                description="Operators and supervisors track production work orders and downtime logs.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="track work orders and machine downtime",
                category="functional_scope",
            ),
            ExtractedRequirementCandidate(
                id="req-perf-usability",
                title="System performance and usability",
                description="Clarify acceptable response speed and operator usability expectations.",
                proposed_status=RequirementStatus.UNCLEAR,
                evidence_quote=perf_quote,
                category="design_ux",
            ),
            ExtractedRequirementCandidate(
                id="req-sec-policy",
                title="Company Security & Access Policies",
                description="No specific company security policies or operator access restrictions are stated.",
                proposed_status=RequirementStatus.MISSING,
                evidence_quote=None,
                category="security_privacy",
            ),
            ExtractedRequirementCandidate(
                id="req-tech-csp",
                title="CSP/CORS headers and password hashing implementation",
                description="Select internal security middleware and password hashing parameters.",
                proposed_status=RequirementStatus.MISSING,
                evidence_quote=None,
                category="security_privacy",
            ),
            ExtractedRequirementCandidate(
                id="req-future-oee",
                title="Predictive OEE Analytics",
                description="Forecast downtime in Phase 2.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="Predictive OEE analytics is scheduled for Phase 2.",
                category="functional_scope",
            ),
        ],
        clarification_questions=[
            ExtractedClarificationCandidate(
                question="What response-time target and usability standard should System performance and usability meet?",
                target_item_id="req-perf-usability",
                target_status=RequirementStatus.UNCLEAR,
                rationale="Clarify operator expectations.",
            ),
            ExtractedClarificationCandidate(
                question="Are there specific privacy laws or company security rules this application must follow (for example, GDPR, DPDP, or extra staff login verification codes)?",
                target_item_id="req-sec-policy",
                target_status=RequirementStatus.MISSING,
                rationale="Speculative boilerplate that should be replaced.",
            ),
            ExtractedClarificationCandidate(
                question="Which password hashing algorithm should we configure?",
                target_item_id="req-tech-csp",
                target_status=RequirementStatus.MISSING,
                rationale="Developer implementation detail.",
            ),
            ExtractedClarificationCandidate(
                question="Should Phase 2 OEE run weekly?",
                target_item_id="req-future-oee",
                target_status=RequirementStatus.UNCLEAR,
                rationale="Deferred.",
            ),
        ],
    )

    response = build_analysis_response(original_request, payload)

    # 1) "System performance and usability" remains a SINGLE combined requirement with exact untouched offsets
    perf_items = [r for r in response.requirements if "performance and usability" in r.title.casefold()]
    assert len(perf_items) == 1
    perf_item = perf_items[0]
    assert perf_item.id == "req-perf-usability"
    assert perf_item.status == RequirementStatus.UNCLEAR
    assert perf_item.subfacet_key is None
    assert perf_item.evidence_quote == perf_quote
    assert perf_item.evidence_items[0].start_offset == perf_start
    assert perf_item.evidence_items[0].end_offset == perf_end
    assert sum(1 for q in response.clarification_questions if q.target_item_id == "req-perf-usability") == 1

    # 2) Speculative GDPR/DPDP/verification-code question was rejected; context-aware policy & operating-env questions generated
    from app.services.completeness import evaluate_completeness

    cat_map = {
        "req-work-orders": "functional_scope",
        "req-perf-usability": "design_ux",
        "req-sec-policy": "security_privacy",
        "req-tech-csp": "security_privacy",
        "req-future-oee": "functional_scope",
    }
    comp = evaluate_completeness(
        original_request=original_request,
        verified_requirements=response.requirements,
        category_by_id=cat_map,
    )
    full_qs, _ = build_clarification_questions(
        requirements=comp.requirements,
        candidates=payload.clarification_questions,
        suggested_questions=comp.suggested_questions,
        category_by_id=cat_map,
        original_request=original_request,
    )

    sec_q = next(q for q in full_qs if q.target_item_id == "req-sec-policy")
    assert "gdpr" not in sec_q.question.casefold()
    assert "dpdp" not in sec_q.question.casefold()
    assert "verification code" not in sec_q.question.casefold()
    assert "company security policies" in sec_q.question.casefold()

    # 3) Missing operating environment is detected alongside "System performance and usability"
    ux_gap_q = next(q for q in full_qs if q.target_item_id == "req-gap-design_ux")
    assert "office desktop computers" in ux_gap_q.question.casefold()
    assert "factory-floor terminals" in ux_gap_q.question.casefold()

    # 4) Canonical ProjectBrief structured sections match rendered_markdown and exclude developer/future-phase questions
    full_brief = build_project_brief(
        comp.requirements,
        category_by_id=cat_map,
        clarification_questions=full_qs,
    )
    assert any("Work Order & Downtime Tracking" in entry for entry in full_brief.confirmed_scope)
    assert any("Predictive OEE Analytics" in entry for entry in full_brief.future_phase_scope)
    assert any("CSP/CORS headers" in entry for entry in full_brief.developer_notes)
    assert any("company security policies" in entry.casefold() for entry in full_brief.client_clarification_questions)
    assert all("hashing algorithm" not in entry.casefold() for entry in full_brief.client_clarification_questions)
    assert all("phase 2 oee" not in entry.casefold() for entry in full_brief.client_clarification_questions)
    assert [d.title for d in full_brief.deliverables] == ["Work Order & Downtime Tracking"]

    assert "## Future-Phase Scope Notes" in full_brief.rendered_markdown
    assert "## Developer Implementation Notes" in full_brief.rendered_markdown
    assert "## Client Clarification Questions" in full_brief.rendered_markdown
    assert "## Deliverables Checklist" in full_brief.rendered_markdown

    # 5) Superseded items populate ProjectBrief.superseded_scope + Markdown heading consistently
    superseded_req = RequirementItem(
        id="req-removed-barcode",
        title="Barcode Label Printing",
        description="Barcode printing excluded after scoping review.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="Barcode label printing was removed from scope.",
        evidence_status=EvidenceStatus.VERIFIED,
        change_status=RequirementChangeStatus.SUPERSEDED,
        decision_owner=DecisionOwner.CLIENT,
    )
    reconciled_brief = build_project_brief(
        [*comp.requirements, superseded_req],
        category_by_id=cat_map,
        clarification_questions=full_qs,
    )
    assert any("Barcode Label Printing" in item for item in reconciled_brief.superseded_scope)
    assert all("Barcode Label Printing" not in item for item in reconciled_brief.confirmed_scope)
    assert "## Superseded / Removed from Scope" in reconciled_brief.rendered_markdown
    assert "Barcode Label Printing" in reconciled_brief.rendered_markdown.split("## Superseded / Removed from Scope", 1)[1]
