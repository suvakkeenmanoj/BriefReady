"""Unit tests for deterministic conflict verification, conditional guardrails, and scope protection."""

import pytest
from pydantic import ValidationError

from app.schemas import (
    AnalysisResponse,
    ClarificationQuestion,
    ConflictItem,
    ConflictRelationship,
    ConflictResolutionStatus,
    EvidenceItem,
    EvidenceSourceId,
    EvidenceStatus,
    ProjectBrief,
    RequirementItem,
    RequirementStatus,
)
from app.schemas.brief import (
    ExtractedConflictCandidate,
    ExtractedConflictEvidenceCandidate,
)
from app.services.conflict_analyzer import analyze_conflicts


def test_direct_adjacent_contradiction_downgrades_confirmed_and_creates_question_target() -> None:
    """Universal free shipping vs. threshold fee emits CONTRADICTION and downgrades CONFIRMED claims."""
    original_request = (
        "Build an e-commerce store. Shipping is free for all orders. "
        "Shipping costs ₹50 for orders below ₹2,000."
    )
    requirements = [
        RequirementItem(
            id="req-free",
            title="Free Shipping Policy",
            description="Offer free shipping for all orders.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Shipping is free for all orders.",
            evidence_status=EvidenceStatus.VERIFIED,
            evidence_items=[
                EvidenceItem(
                    source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                    quote="Shipping is free for all orders.",
                    start_offset=original_request.index("Shipping is free for all orders."),
                    end_offset=original_request.index("Shipping is free for all orders.")
                    + len("Shipping is free for all orders."),
                    verification_status=EvidenceStatus.VERIFIED,
                )
            ],
        ),
        RequirementItem(
            id="req-fee",
            title="Under-Threshold Shipping Fee",
            description="Charge ₹50 below ₹2,000.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Shipping costs ₹50 for orders below ₹2,000.",
            evidence_status=EvidenceStatus.VERIFIED,
            evidence_items=[
                EvidenceItem(
                    source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                    quote="Shipping costs ₹50 for orders below ₹2,000.",
                    start_offset=original_request.index("Shipping costs ₹50 for orders below ₹2,000."),
                    end_offset=original_request.index("Shipping costs ₹50 for orders below ₹2,000.")
                    + len("Shipping costs ₹50 for orders below ₹2,000."),
                    verification_status=EvidenceStatus.VERIFIED,
                )
            ],
        ),
    ]

    outcome = analyze_conflicts(
        {EvidenceSourceId.ORIGINAL_REQUEST.value: original_request},
        requirements,
    )

    assert len(outcome.conflicts) == 1
    conflict = outcome.conflicts[0]
    assert conflict.relationship == ConflictRelationship.CONTRADICTION
    assert conflict.resolution_status == ConflictResolutionStatus.UNRESOLVED
    assert len(conflict.evidence_items) >= 2
    assert all(ev.verification_status == EvidenceStatus.VERIFIED for ev in conflict.evidence_items)
    assert set(conflict.involved_requirement_ids) == {"req-free", "req-fee"}

    by_id = {item.id: item for item in outcome.requirements}
    assert by_id["req-free"].status == RequirementStatus.UNCLEAR
    assert by_id["req-free"].evidence_status == EvidenceStatus.VERIFIED
    assert "Downgraded from CONFIRMED" in (by_id["req-free"].evidence_note or "")
    assert by_id["req-fee"].status == RequirementStatus.UNCLEAR
    assert outcome.conflict_target_by_id[conflict.conflict_id] in {"req-free", "req-fee"}
    assert outcome.conflict_target_by_id[conflict.conflict_id] in outcome.suggested_questions


def test_distant_long_request_contradictions_detected_across_paragraphs() -> None:
    """Contradictory statements separated by multiple paragraphs are detected with verified spans."""
    original_request = (
        "We need a healthcare diagnostic portal where our total budget is ₹50,000.\n\n"
        "Doctors should manage appointment schedules and test reports cleanly on mobile and desktop.\n\n"
        "Patients must be able to filter lab packages by location and download invoices easily.\n\n"
        "Separately, finance confirmed the store does not require online payments, "
        "though checkout should accept UPI for instant confirmations. "
        "Finance also noted the allocated budget for this website build is ₹2,00,000 "
        "and launch must finish within 2 weeks, while legal sign-off needs launch within 3 months."
    )
    requirements = [
        RequirementItem(
            id="req-budget-1",
            title="Initial Budget",
            description="Budget is ₹50,000.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="total budget is ₹50,000",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-budget-2",
            title="Finance Budget",
            description="Allocated ₹2,00,000 budget.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="allocated budget for this website build is ₹2,00,000",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
    ]

    outcome = analyze_conflicts(
        {EvidenceSourceId.ORIGINAL_REQUEST.value: original_request},
        requirements,
        category_by_id={"req-budget-1": "budget", "req-budget-2": "budget"},
    )

    relationships = [c.relationship for c in outcome.conflicts]
    assert relationships.count(ConflictRelationship.CONTRADICTION) >= 3
    titles = " ".join(c.title.lower() for c in outcome.conflicts)
    assert "online payment" in titles
    assert "budget" in titles
    assert "timeline" in titles
    for conflict in outcome.conflicts:
        for ev in conflict.evidence_items:
            assert ev.start_offset is not None and ev.end_offset is not None
            assert original_request[ev.start_offset : ev.end_offset] == ev.quote


def test_compatible_conditional_rules_and_cleanly_disjoint_rules() -> None:
    """Compatible overlapping conditions become CONDITIONAL_OVERLAP; cleanly disjoint tiers emit none."""
    conditional_request = (
        "Shipping is free for premium members. "
        "Shipping costs ₹50 for orders below ₹2,000. "
        "Large appliances have an additional ₹100 handling charge."
    )
    rules = [
        RequirementItem(
            id="req-prem",
            title="Premium Free Shipping",
            description="Free shipping for premium members.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Shipping is free for premium members.",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-under",
            title="Small Order Shipping Fee",
            description="₹50 shipping below ₹2,000.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Shipping costs ₹50 for orders below ₹2,000.",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-app",
            title="Appliance Handling Charge",
            description="Additional ₹100 handling charge for large appliances.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Large appliances have an additional ₹100 handling charge.",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
    ]
    # Even if AI falsely classifies scoped conditional rules as CONTRADICTION, guardrail reclassifies
    candidate_misclassified = [
        ExtractedConflictCandidate(
            id="cand-cond",
            title="Shipping Fee & Exception Precedence",
            involved_requirement_ids=["req-prem", "req-under", "req-app"],
            proposed_relationship=ConflictRelationship.CONTRADICTION,
            explanation="Premium members get free shipping while under-₹2,000 orders cost ₹50 and appliances incur ₹100 handling.",
            evidence_passages=[
                ExtractedConflictEvidenceCandidate(quote="Shipping is free for premium members."),
                ExtractedConflictEvidenceCandidate(quote="Shipping costs ₹50 for orders below ₹2,000."),
                ExtractedConflictEvidenceCandidate(quote="Large appliances have an additional ₹100 handling charge."),
            ],
        )
    ]

    outcome = analyze_conflicts(
        {EvidenceSourceId.ORIGINAL_REQUEST.value: conditional_request},
        rules,
        candidate_conflicts=candidate_misclassified,
    )
    assert len(outcome.conflicts) == 1
    assert outcome.conflicts[0].relationship == ConflictRelationship.CONDITIONAL_OVERLAP
    assert outcome.conflicts[0].resolution_status == ConflictResolutionStatus.NEEDS_REVIEW
    assert len(outcome.conflicts[0].evidence_items) == 3
    by_id = {r.id: r for r in outcome.requirements}
    assert by_id["req-prem"].status == RequirementStatus.CONFIRMED
    review_target_id = outcome.conflict_target_by_id[outcome.conflicts[0].conflict_id]
    assert by_id[review_target_id].status == RequirementStatus.UNCLEAR

    # Cleanly disjoint threshold rules produce conflicts = [] even if a candidate wrongly flags them
    disjoint_request = (
        "Shipping is free for orders ₹2,000 and above. "
        "Shipping costs ₹50 for orders below ₹2,000."
    )
    disjoint_candidate = [
        ExtractedConflictCandidate(
            id="cand-disjoint",
            title="Shipping Threshold",
            proposed_relationship=ConflictRelationship.CONTRADICTION,
            explanation="Different shipping fees by threshold.",
            evidence_passages=[
                ExtractedConflictEvidenceCandidate(quote="Shipping is free for orders ₹2,000 and above."),
                ExtractedConflictEvidenceCandidate(quote="Shipping costs ₹50 for orders below ₹2,000."),
            ],
        )
    ]
    disjoint_outcome = analyze_conflicts(
        {EvidenceSourceId.ORIGINAL_REQUEST.value: disjoint_request},
        [],
        candidate_conflicts=disjoint_candidate,
    )
    assert disjoint_outcome.conflicts == []
    assert any("cleanly disjoint" in w for w in disjoint_outcome.warnings)


def test_ambiguous_possible_conflict_downgrades_exclusive_confirmed_or_keeps_unclear() -> None:
    """Ambiguous POSSIBLE_CONFLICT emits NEEDS_REVIEW and protects mutually exclusive CONFIRMED claims."""
    text = (
        "Checkout supports online payments only for express deliveries. "
        "Storefront should allow COD when customers call support."
    )
    reqs = [
        RequirementItem(
            id="req-express",
            title="Express Online Payment Rule",
            description="Online payments only for express.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="online payments only for express deliveries",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-cod-phone",
            title="Phone COD Exception",
            description="Allow COD on support calls.",
            status=RequirementStatus.UNCLEAR,
            evidence_quote="allow COD when customers call support",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
    ]
    candidates = [
        ExtractedConflictCandidate(
            id="c-ambig",
            title="Express Phone COD Exception",
            involved_requirement_ids=["req-express", "req-cod-phone"],
            proposed_relationship=ConflictRelationship.POSSIBLE_CONFLICT,
            explanation="Unclear whether phone-order COD applies to express deliveries.",
            evidence_passages=[
                ExtractedConflictEvidenceCandidate(quote="online payments only for express deliveries"),
                ExtractedConflictEvidenceCandidate(quote="allow COD when customers call support"),
            ],
        )
    ]

    outcome = analyze_conflicts({EvidenceSourceId.ORIGINAL_REQUEST.value: text}, reqs, candidates)
    assert len(outcome.conflicts) == 1
    assert outcome.conflicts[0].relationship == ConflictRelationship.POSSIBLE_CONFLICT
    assert outcome.conflicts[0].resolution_status == ConflictResolutionStatus.NEEDS_REVIEW
    by_id = {r.id: r for r in outcome.requirements}
    assert by_id["req-express"].status == RequirementStatus.UNCLEAR
    assert by_id["req-cod-phone"].status == RequirementStatus.UNCLEAR


def test_unverifiable_conflict_quotes_rejected_and_two_source_repeated_phrases_disambiguated() -> None:
    """Absent/wrong-source conflict quotes are rejected; repeated phrases resolve to distinct spans."""
    sources = {
        EvidenceSourceId.ORIGINAL_REQUEST.value: (
            "Section 1: Standard policy says no online payments. "
            "Section 2: Checkout says no online payments for bulk orders, wait—accept UPI."
        ),
        EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value: (
            "Client confirmed: no online payments after all, remove UPI."
        ),
    }

    fabricated = [
        ExtractedConflictCandidate(
            id="c-fake",
            title="Fabricated Conflict",
            proposed_relationship=ConflictRelationship.CONTRADICTION,
            explanation="Fake conflict quote.",
            evidence_passages=[
                ExtractedConflictEvidenceCandidate(
                    source_id=EvidenceSourceId.ORIGINAL_REQUEST.value,
                    quote="Accept Stripe globally",  # fabricated!
                ),
                ExtractedConflictEvidenceCandidate(
                    source_id=EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value,
                    quote="accept UPI",  # only in original_request, wrong source!
                ),
            ],
        )
    ]
    rejected_outcome = analyze_conflicts(sources, [], candidate_conflicts=fabricated)
    assert len(rejected_outcome.warnings) >= 2
    # Candidate itself was ignored (no c-fake ID present)
    assert all(c.conflict_id != "c-fake" for c in rejected_outcome.conflicts)

    repeated = [
        ExtractedConflictCandidate(
            id="c-multi-src",
            title="Repeated Phrase Across Two Sources",
            proposed_relationship=ConflictRelationship.CONTRADICTION,
            explanation="Conflicting 'no online payments' vs clarification statement.",
            evidence_passages=[
                ExtractedConflictEvidenceCandidate(
                    source_id=EvidenceSourceId.ORIGINAL_REQUEST.value,
                    quote="no online payments",
                ),
                ExtractedConflictEvidenceCandidate(
                    source_id=EvidenceSourceId.ORIGINAL_REQUEST.value,
                    quote="no online payments",
                ),
                ExtractedConflictEvidenceCandidate(
                    source_id=EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value,
                    quote="no online payments",
                ),
            ],
        )
    ]
    multi_outcome = analyze_conflicts(sources, [], candidate_conflicts=repeated)
    c_multi = next(c for c in multi_outcome.conflicts if c.conflict_id == "c-multi-src")
    assert len(c_multi.evidence_items) == 3
    spans = [(ev.source_id.value, ev.start_offset, ev.end_offset) for ev in c_multi.evidence_items]
    assert len(set(spans)) == 3
    assert spans[0][0] == EvidenceSourceId.ORIGINAL_REQUEST.value
    assert spans[1][0] == EvidenceSourceId.ORIGINAL_REQUEST.value
    assert spans[0][1] < spans[1][1]
    assert spans[2][0] == EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value
    for ev in c_multi.evidence_items:
        assert sources[ev.source_id.value][ev.start_offset : ev.end_offset] == ev.quote


def test_missing_requirements_never_conflicts_and_response_validator_enforces_parity() -> None:
    """MISSING items cannot participate in conflicts and schema validator enforces 1:1 links."""
    text = "Build a booking website for our bakery."
    missing_req = RequirementItem(
        id="req-gap-budget",
        title="Budget",
        description="Not stated.",
        status=RequirementStatus.MISSING,
        evidence_quote=None,
        evidence_status=EvidenceStatus.NOT_APPLICABLE,
    )
    confirmed_req = RequirementItem(
        id="req-site",
        title="Booking Website",
        description="Booking site for bakery.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="booking website",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    cand = [
        ExtractedConflictCandidate(
            id="c-miss",
            title="Budget Missing Conflict",
            involved_requirement_ids=["req-gap-budget"],
            proposed_relationship=ConflictRelationship.CONTRADICTION,
            explanation="Budget is missing.",
            evidence_passages=[
                ExtractedConflictEvidenceCandidate(quote="booking website"),
                ExtractedConflictEvidenceCandidate(quote="our bakery"),
            ],
        )
    ]
    outcome = analyze_conflicts({EvidenceSourceId.ORIGINAL_REQUEST.value: text}, [missing_req, confirmed_req], cand)
    assert outcome.conflicts == []
    assert any("MISSING" in w for w in outcome.warnings)

    ev1 = EvidenceItem(
        source_id=EvidenceSourceId.ORIGINAL_REQUEST,
        quote="booking",
        start_offset=8,
        end_offset=15,
        verification_status=EvidenceStatus.VERIFIED,
    )
    ev2 = EvidenceItem(
        source_id=EvidenceSourceId.ORIGINAL_REQUEST,
        quote="bakery",
        start_offset=32,
        end_offset=38,
        verification_status=EvidenceStatus.VERIFIED,
    )
    with pytest.raises(ValidationError):
        ConflictItem(
            conflict_id="conf-short",
            title="Too few passages",
            relationship=ConflictRelationship.CONTRADICTION,
            explanation="Only one evidence item.",
            evidence_items=[ev1],
            resolution_status=ConflictResolutionStatus.UNRESOLVED,
        )

    brief = ProjectBrief(
        summary="Summary",
        confirmed_scope=[],
        unresolved_decisions=["Missing budget"],
        deliverables=[],
        rendered_markdown="# Project Brief\n\n## Summary\nSummary",
    )
    with pytest.raises(ValidationError):
        AnalysisResponse(
            original_request=text,
            requirements=[missing_req, confirmed_req],
            clarification_questions=[
                ClarificationQuestion(
                    id="q-1",
                    question="What is your budget?",
                    target_item_id="req-gap-budget",
                    target_status=RequirementStatus.MISSING,
                    linked_conflict_id="conf-bad",
                )
            ],
            conflicts=[
                ConflictItem(
                    conflict_id="conf-bad",
                    title="Invalid Missing Link",
                    involved_requirement_ids=["req-gap-budget"],
                    relationship=ConflictRelationship.CONTRADICTION,
                    explanation="Cannot involve missing.",
                    evidence_items=[ev1, ev2],
                    resolution_status=ConflictResolutionStatus.UNRESOLVED,
                    linked_question_id="q-1",
                )
            ],
            project_brief=brief,
        )
