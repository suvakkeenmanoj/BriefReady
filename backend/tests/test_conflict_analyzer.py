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
from app.services.conflict_analyzer import (
    _assess_timeline_intervals,
    _has_disjoint_candidate_budgets,
    _is_mutually_exclusive_possible_conflict,
    _verify_candidate_conflict_passages,
    analyze_conflicts,
)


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
        "and launch must finish within 2 weeks, while legal sign-off requires the launch to happen no earlier than 3 months."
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

    direct_warnings: list[str] = []
    repeated_passages = [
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
    ]
    direct_verified = _verify_candidate_conflict_passages(
        sources,
        repeated_passages,
        "Direct Repeated Span Check",
        direct_warnings,
    )
    assert len(direct_verified) == 3
    direct_spans = [(ev.source_id.value, ev.start_offset, ev.end_offset) for ev in direct_verified]
    assert len(set(direct_spans)) == 3
    assert direct_spans[0][1] < direct_spans[1][1]
    assert direct_spans[2][0] == EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value

    repeated_without_opposition = [
        ExtractedConflictCandidate(
            id="c-repeat-only",
            title="Repeated Identical Phrases Without Opposition",
            proposed_relationship=ConflictRelationship.CONTRADICTION,
            explanation="Three identical mentions without an opposing rule.",
            evidence_passages=repeated_passages,
        )
    ]
    isolated_no_opposition_sources = {
        EvidenceSourceId.ORIGINAL_REQUEST.value: (
            "Section 1: Standard policy says no online payments. "
            "Section 2: Checkout still says no online payments."
        ),
        EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value: (
            "Client confirmed: no online payments after all."
        ),
    }
    unopposed_outcome = analyze_conflicts(
        isolated_no_opposition_sources,
        [],
        candidate_conflicts=repeated_without_opposition,
    )
    assert unopposed_outcome.conflicts == []
    assert any("fewer than two distinct statements" in w for w in unopposed_outcome.warnings)

    repeated = [
        ExtractedConflictCandidate(
            id="c-multi-src",
            title="Repeated Phrase Across Two Sources",
            proposed_relationship=ConflictRelationship.CONTRADICTION,
            explanation="Conflicting 'no online payments' across sources vs UPI allowance.",
            evidence_passages=[
                *repeated_passages,
                ExtractedConflictEvidenceCandidate(
                    source_id=EvidenceSourceId.ORIGINAL_REQUEST.value,
                    quote="accept UPI",
                ),
            ],
        )
    ]
    multi_outcome = analyze_conflicts(sources, [], candidate_conflicts=repeated)
    c_multi = next(c for c in multi_outcome.conflicts if c.conflict_id == "c-multi-src")
    assert len(c_multi.evidence_items) == 4
    spans = [(ev.source_id.value, ev.start_offset, ev.end_offset) for ev in c_multi.evidence_items]
    assert len(set(spans)) == 4
    assert spans[0][0] == EvidenceSourceId.ORIGINAL_REQUEST.value
    assert spans[1][0] == EvidenceSourceId.ORIGINAL_REQUEST.value
    assert spans[0][1] < spans[1][1]
    assert spans[2][0] == EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value
    assert spans[3][0] == EvidenceSourceId.ORIGINAL_REQUEST.value
    assert c_multi.evidence_items[3].quote == "accept UPI"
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


def test_candidate_contradiction_rejected_without_opposing_evidence_and_protects_confirmed_scope() -> None:
    """Major #7: Unopposed duplicates, same-side negations, and plain features never emit false contradictions."""
    text = (
        "Checkout supports no online payments. Later note: no online payments. "
        "Admin also confirmed online payments are not allowed. "
        "Users need dark mode in settings. Users can export PDF invoices. "
        "Admin dashboard only manages inventory. Customers view past orders."
    )
    reqs = [
        RequirementItem(
            id="req-no-online",
            title="Offline Payments Only",
            description="No online payments.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="no online payments",
            evidence_status=EvidenceStatus.VERIFIED,
            evidence_items=[
                EvidenceItem(
                    source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                    quote="no online payments",
                    start_offset=text.index("no online payments"),
                    end_offset=text.index("no online payments") + len("no online payments"),
                    verification_status=EvidenceStatus.VERIFIED,
                )
            ],
        ),
        RequirementItem(
            id="req-admin-inv",
            title="Admin Inventory Scope",
            description="Admin dashboard only manages inventory.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Admin dashboard only manages inventory.",
            evidence_status=EvidenceStatus.VERIFIED,
            evidence_items=[
                EvidenceItem(
                    source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                    quote="Admin dashboard only manages inventory.",
                    start_offset=text.index("Admin dashboard only manages inventory."),
                    end_offset=text.index("Admin dashboard only manages inventory.")
                    + len("Admin dashboard only manages inventory."),
                    verification_status=EvidenceStatus.VERIFIED,
                )
            ],
        ),
    ]
    candidates = [
        ExtractedConflictCandidate(
            id="c-dup-punct",
            title="Punctuation Variant Duplicate",
            involved_requirement_ids=["req-no-online"],
            proposed_relationship=ConflictRelationship.CONTRADICTION,
            explanation="Repeated no online payments.",
            evidence_passages=[
                ExtractedConflictEvidenceCandidate(quote="no online payments"),
                ExtractedConflictEvidenceCandidate(quote="no online payments."),
            ],
        ),
        ExtractedConflictCandidate(
            id="c-same-side-neg",
            title="Same-Side Double Negation",
            involved_requirement_ids=["req-no-online"],
            proposed_relationship=ConflictRelationship.CONTRADICTION,
            explanation="Both say online payments are excluded.",
            evidence_passages=[
                ExtractedConflictEvidenceCandidate(quote="no online payments"),
                ExtractedConflictEvidenceCandidate(quote="online payments are not allowed"),
            ],
        ),
        ExtractedConflictCandidate(
            id="c-additive",
            title="Additive Features Misclassified",
            proposed_relationship=ConflictRelationship.CONTRADICTION,
            explanation="Dark mode vs PDF export.",
            evidence_passages=[
                ExtractedConflictEvidenceCandidate(quote="Users need dark mode in settings."),
                ExtractedConflictEvidenceCandidate(quote="Users can export PDF invoices."),
            ],
        ),
        ExtractedConflictCandidate(
            id="c-non-excl-only",
            title="Non-Exclusive Possible Conflict",
            involved_requirement_ids=["req-admin-inv"],
            proposed_relationship=ConflictRelationship.POSSIBLE_CONFLICT,
            explanation="Separate admin and customer roles.",
            evidence_passages=[
                ExtractedConflictEvidenceCandidate(quote="Admin dashboard only manages inventory."),
                ExtractedConflictEvidenceCandidate(quote="Customers view past orders."),
            ],
        ),
    ]

    outcome = analyze_conflicts({EvidenceSourceId.ORIGINAL_REQUEST.value: text}, reqs, candidates)
    assert all(c.relationship != ConflictRelationship.CONTRADICTION for c in outcome.conflicts)
    assert [c.conflict_id for c in outcome.conflicts] == ["c-non-excl-only"]
    assert outcome.conflicts[0].resolution_status == ConflictResolutionStatus.NEEDS_REVIEW
    by_id = {r.id: r for r in outcome.requirements}
    assert by_id["req-no-online"].status == RequirementStatus.CONFIRMED
    assert by_id["req-admin-inv"].status == RequirementStatus.CONFIRMED


def test_possible_conflict_upgraded_by_stronger_deterministic_contradiction_with_single_question() -> None:
    """Major #8: Weak Gemini POSSIBLE_CONFLICT never suppresses deterministic CONTRADICTION on same spans."""
    text = "Project launch in 2 weeks. Project completion in 8 weeks."
    reqs = [
        RequirementItem(
            id="req-2w",
            title="2-Week Launch",
            description="Launch in 2 weeks.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Project launch in 2 weeks.",
            evidence_status=EvidenceStatus.VERIFIED,
            evidence_items=[
                EvidenceItem(
                    source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                    quote="Project launch in 2 weeks.",
                    start_offset=text.index("Project launch in 2 weeks."),
                    end_offset=text.index("Project launch in 2 weeks.") + len("Project launch in 2 weeks."),
                    verification_status=EvidenceStatus.VERIFIED,
                )
            ],
        ),
        RequirementItem(
            id="req-8w",
            title="8-Week Completion",
            description="Completion in 8 weeks.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Project completion in 8 weeks.",
            evidence_status=EvidenceStatus.VERIFIED,
            evidence_items=[
                EvidenceItem(
                    source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                    quote="Project completion in 8 weeks.",
                    start_offset=text.index("Project completion in 8 weeks."),
                    end_offset=text.index("Project completion in 8 weeks.") + len("Project completion in 8 weeks."),
                    verification_status=EvidenceStatus.VERIFIED,
                )
            ],
        ),
    ]
    weak_candidate = [
        ExtractedConflictCandidate(
            id="cand-weak-timeline",
            title="Possible Timeline Difference",
            involved_requirement_ids=["req-2w", "req-8w"],
            proposed_relationship=ConflictRelationship.POSSIBLE_CONFLICT,
            explanation="Launch vs completion may overlap.",
            evidence_passages=[
                ExtractedConflictEvidenceCandidate(quote="Project launch in 2 weeks."),
                ExtractedConflictEvidenceCandidate(quote="Project completion in 8 weeks."),
            ],
            clarification_question="Could 2 weeks and 8 weeks refer to different milestones?",
        )
    ]

    outcome = analyze_conflicts(
        {EvidenceSourceId.ORIGINAL_REQUEST.value: text},
        reqs,
        candidate_conflicts=weak_candidate,
        category_by_id={"req-2w": "timeline_constraints", "req-8w": "timeline_constraints"},
    )
    assert len(outcome.conflicts) == 1
    upgraded = outcome.conflicts[0]
    assert upgraded.conflict_id != "cand-weak-timeline"
    assert upgraded.relationship == ConflictRelationship.CONTRADICTION
    assert upgraded.resolution_status == ConflictResolutionStatus.UNRESOLVED
    assert set(upgraded.involved_requirement_ids) == {"req-2w", "req-8w"}
    assert len(outcome.conflict_target_by_id) == 1
    by_id = {r.id: r for r in outcome.requirements}
    assert by_id["req-2w"].status == RequirementStatus.UNCLEAR
    assert by_id["req-8w"].status == RequirementStatus.UNCLEAR


def test_compatible_timeline_upper_bounds_do_not_contradict_while_incompatible_bounds_do() -> None:
    """Decision 1 + Major #9 + Minor 673: Separated interval incompatibility, significance, and overflow safety."""
    # Direct separation verification between incompatibility and material significance
    narrow_eval = _assess_timeline_intervals((0.0, 10.0), (12.0, float("inf")))
    assert narrow_eval.is_incompatible is True
    assert narrow_eval.is_materially_significant is False
    assert narrow_eval.gap_days == 2.0
    assert narrow_eval.relationship == ConflictRelationship.POSSIBLE_CONFLICT
    assert narrow_eval.resolution_status == ConflictResolutionStatus.NEEDS_REVIEW

    major_eval = _assess_timeline_intervals((0.0, 14.0), (90.0, float("inf")))
    assert major_eval.is_incompatible is True
    assert major_eval.is_materially_significant is True
    assert major_eval.relationship == ConflictRelationship.CONTRADICTION
    assert major_eval.resolution_status == ConflictResolutionStatus.UNRESOLVED

    compat_eval = _assess_timeline_intervals((0.0, 14.0), (0.0, 42.0))
    assert compat_eval.is_incompatible is False
    assert compat_eval.is_materially_significant is False
    assert compat_eval.relationship is None

    # Compatible timeline intervals must NOT produce conflicts
    for compat_text in [
        "Project launch within 2 weeks. Legal sign-off launch within 6 weeks.",
        "Project launch at least 2 weeks out. Project launch within 6 weeks.",
        "After 5 years of spreadsheets, launch the web portal within 4 weeks.",
    ]:
        compat_outcome = analyze_conflicts({EvidenceSourceId.ORIGINAL_REQUEST.value: compat_text}, [])
        assert compat_outcome.conflicts == []

    # Narrowly disjoint bounds ("within 10 days" vs "no earlier than 12 days") must NOT be treated as compatible
    narrow_text = "Complete project launch within 10 days. Complete project launch no earlier than 12 days."
    narrow_reqs = [
        RequirementItem(
            id="req-10d",
            title="10-Day Upper Bound",
            description="Complete within 10 days.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Complete project launch within 10 days.",
            evidence_status=EvidenceStatus.VERIFIED,
            evidence_items=[
                EvidenceItem(
                    source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                    quote="Complete project launch within 10 days.",
                    start_offset=narrow_text.index("Complete project launch within 10 days."),
                    end_offset=narrow_text.index("Complete project launch within 10 days.")
                    + len("Complete project launch within 10 days."),
                    verification_status=EvidenceStatus.VERIFIED,
                )
            ],
        ),
        RequirementItem(
            id="req-12d",
            title="12-Day Lower Bound",
            description="Complete no earlier than 12 days.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Complete project launch no earlier than 12 days.",
            evidence_status=EvidenceStatus.VERIFIED,
            evidence_items=[
                EvidenceItem(
                    source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                    quote="Complete project launch no earlier than 12 days.",
                    start_offset=narrow_text.index("Complete project launch no earlier than 12 days."),
                    end_offset=narrow_text.index("Complete project launch no earlier than 12 days.")
                    + len("Complete project launch no earlier than 12 days."),
                    verification_status=EvidenceStatus.VERIFIED,
                )
            ],
        ),
    ]
    narrow_outcome = analyze_conflicts(
        {EvidenceSourceId.ORIGINAL_REQUEST.value: narrow_text},
        narrow_reqs,
        category_by_id={"req-10d": "timeline_constraints", "req-12d": "timeline_constraints"},
    )
    assert len(narrow_outcome.conflicts) == 1
    assert narrow_outcome.conflicts[0].relationship == ConflictRelationship.POSSIBLE_CONFLICT
    assert narrow_outcome.conflicts[0].resolution_status == ConflictResolutionStatus.NEEDS_REVIEW
    assert "disjoint" in narrow_outcome.conflicts[0].explanation.lower()
    narrow_by_id = {r.id: r for r in narrow_outcome.requirements}
    assert narrow_by_id["req-10d"].status == RequirementStatus.UNCLEAR
    assert narrow_by_id["req-12d"].status == RequirementStatus.UNCLEAR

    # Genuinely incompatible major timeline bounds emit CONTRADICTION (UNRESOLVED)
    for incompatible_text in [
        "Project launch within 2 weeks. Legal sign-off requires launch no earlier than 3 months.",
        "Project launch within 2 weeks. Project completion requires a minimum of 3 months.",
        "Project launch within 2 weeks. Project release is not before 3 months.",
        "Project launch within 2 weeks. Project release at least 6 weeks out.",
        "Project launch in 2 weeks. Project completion in 8 weeks.",
    ]:
        incompat_outcome = analyze_conflicts({EvidenceSourceId.ORIGINAL_REQUEST.value: incompatible_text}, [])
        assert any(c.relationship == ConflictRelationship.CONTRADICTION for c in incompat_outcome.conflicts)

    # Minor 673: overflow/huge integer duration strings never crash with OverflowError or int_max_str_digits ValueError
    huge_float_text = f"Project launch in {'1' + ('0' * 309)} days. Build booking portal."
    huge_digits_text = f"Project launch in {'9' * 4500} days. Build booking portal."
    assert analyze_conflicts({EvidenceSourceId.ORIGINAL_REQUEST.value: huge_float_text}, []).conflicts == []
    assert analyze_conflicts({EvidenceSourceId.ORIGINAL_REQUEST.value: huge_digits_text}, []).conflicts == []


def test_deterministic_conflict_preserves_selected_clause_offsets_after_skipped_phase2_match() -> None:
    """Major #10: Skipped Phase 2 occurrence must never hijack later selected clause offsets."""
    text = "Phase 2 will Offer nationwide shipping. No shipping in MVP. Offer nationwide shipping."
    outcome = analyze_conflicts({EvidenceSourceId.ORIGINAL_REQUEST.value: text}, [])
    assert len(outcome.conflicts) == 1
    ship_conflict = outcome.conflicts[0]
    expected_start = text.rindex("Offer nationwide shipping")
    matched_inclusion = next(ev for ev in ship_conflict.evidence_items if ev.quote == "Offer nationwide shipping")
    assert matched_inclusion.start_offset == expected_start
    assert matched_inclusion.end_offset == expected_start + len("Offer nationwide shipping")
    assert text[matched_inclusion.start_offset : matched_inclusion.end_offset] == matched_inclusion.quote


def test_free_shipping_and_handling_surcharge_emit_conditional_overlap_not_contradiction() -> None:
    """Major #11: Appliance handling charges never falsely trigger base shipping contradictions."""
    text = "Shipping is free for all orders. Large appliances have an additional ₹100 handling charge."
    reqs = [
        RequirementItem(
            id="req-free",
            title="Universal Free Shipping",
            description="Free shipping on all orders.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Shipping is free for all orders.",
            evidence_status=EvidenceStatus.VERIFIED,
            evidence_items=[
                EvidenceItem(
                    source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                    quote="Shipping is free for all orders.",
                    start_offset=0,
                    end_offset=len("Shipping is free for all orders."),
                    verification_status=EvidenceStatus.VERIFIED,
                )
            ],
        ),
        RequirementItem(
            id="req-app",
            title="Appliance Handling Surcharge",
            description="Additional ₹100 handling charge for large appliances.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Large appliances have an additional ₹100 handling charge.",
            evidence_status=EvidenceStatus.VERIFIED,
            evidence_items=[
                EvidenceItem(
                    source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                    quote="Large appliances have an additional ₹100 handling charge.",
                    start_offset=text.index("Large appliances"),
                    end_offset=len(text),
                    verification_status=EvidenceStatus.VERIFIED,
                )
            ],
        ),
    ]

    # Deterministic detection path (u + h)
    det_outcome = analyze_conflicts({EvidenceSourceId.ORIGINAL_REQUEST.value: text}, reqs)
    assert len(det_outcome.conflicts) == 1
    assert det_outcome.conflicts[0].relationship == ConflictRelationship.CONDITIONAL_OVERLAP
    assert det_outcome.conflicts[0].resolution_status == ConflictResolutionStatus.NEEDS_REVIEW
    det_by_id = {r.id: r for r in det_outcome.requirements}
    assert det_by_id["req-free"].status == RequirementStatus.CONFIRMED
    assert det_by_id["req-app"].status == RequirementStatus.CONFIRMED

    # Gemini candidate misclassified as CONTRADICTION path
    gemini_cand = [
        ExtractedConflictCandidate(
            id="cand-ship-handling",
            title="Free Shipping vs Appliance Handling",
            involved_requirement_ids=["req-free", "req-app"],
            proposed_relationship=ConflictRelationship.CONTRADICTION,
            explanation="Free shipping conflicts with ₹100 appliance handling charge.",
            evidence_passages=[
                ExtractedConflictEvidenceCandidate(quote="Shipping is free for all orders."),
                ExtractedConflictEvidenceCandidate(quote="Large appliances have an additional ₹100 handling charge."),
            ],
        )
    ]
    cand_outcome = analyze_conflicts(
        {EvidenceSourceId.ORIGINAL_REQUEST.value: text},
        reqs,
        candidate_conflicts=gemini_cand,
    )
    assert len(cand_outcome.conflicts) == 1
    assert cand_outcome.conflicts[0].relationship == ConflictRelationship.CONDITIONAL_OVERLAP
    assert cand_outcome.conflicts[0].resolution_status == ConflictResolutionStatus.NEEDS_REVIEW
    cand_by_id = {r.id: r for r in cand_outcome.requirements}
    assert cand_by_id["req-free"].status == RequirementStatus.CONFIRMED
    assert cand_by_id["req-app"].status == RequirementStatus.CONFIRMED

    # Coexisting u + b + h (ANTIGRAVITY.md:177-185)
    coexist_text = (
        "Shipping is free for all orders. "
        "Shipping costs ₹50 for orders below ₹2,000. "
        "Large appliances have an additional ₹100 handling charge."
    )
    coexist_outcome = analyze_conflicts({EvidenceSourceId.ORIGINAL_REQUEST.value: coexist_text}, [])
    rels = {c.relationship for c in coexist_outcome.conflicts}
    assert rels == {ConflictRelationship.CONTRADICTION, ConflictRelationship.CONDITIONAL_OVERLAP}
    contradiction = next(c for c in coexist_outcome.conflicts if c.relationship == ConflictRelationship.CONTRADICTION)
    contradiction_quotes = " ".join(ev.quote for ev in contradiction.evidence_items)
    assert "₹50" in contradiction_quotes
    assert "handling charge" not in contradiction_quotes.lower()

    # Explicitly clarified stacking produces no spurious handling conflict on deterministic or candidate paths
    stacked_text = (
        "Shipping is free for all orders. "
        "Large appliances have an additional ₹100 handling charge in addition to free shipping."
    )
    assert analyze_conflicts({EvidenceSourceId.ORIGINAL_REQUEST.value: stacked_text}, []).conflicts == []
    stacked_cand = [
        ExtractedConflictCandidate(
            id="cand-stacked",
            title="Stacked Handling Rule",
            proposed_relationship=ConflictRelationship.CONTRADICTION,
            explanation="Free shipping vs stacked handling.",
            evidence_passages=[
                ExtractedConflictEvidenceCandidate(quote="Shipping is free for all orders."),
                ExtractedConflictEvidenceCandidate(
                    quote="Large appliances have an additional ₹100 handling charge in addition to free shipping."
                ),
            ],
        )
    ]
    assert (
        analyze_conflicts({EvidenceSourceId.ORIGINAL_REQUEST.value: stacked_text}, [], candidate_conflicts=stacked_cand).conflicts
        == []
    )


def test_conflict_attribution_completes_missing_side_and_ignores_unrelated_model_requirement_ids() -> None:
    """Major #12 + Security Finding 1: Evidence determines attribution; unrelated LLM IDs never downgrade scope."""
    text = "Checkout accepts no online payments. Checkout must accept UPI. Include dark mode in settings."
    reqs = [
        RequirementItem(
            id="req-no-pay",
            title="No Online Payments",
            description="No online payments.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="no online payments",
            evidence_status=EvidenceStatus.VERIFIED,
            evidence_items=[
                EvidenceItem(
                    source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                    quote="no online payments",
                    start_offset=text.index("no online payments"),
                    end_offset=text.index("no online payments") + len("no online payments"),
                    verification_status=EvidenceStatus.VERIFIED,
                )
            ],
        ),
        RequirementItem(
            id="req-upi",
            title="UPI Payment Support",
            description="Accept UPI.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="accept UPI",
            evidence_status=EvidenceStatus.VERIFIED,
            evidence_items=[
                EvidenceItem(
                    source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                    quote="accept UPI",
                    start_offset=text.index("accept UPI"),
                    end_offset=text.index("accept UPI") + len("accept UPI"),
                    verification_status=EvidenceStatus.VERIFIED,
                )
            ],
        ),
        RequirementItem(
            id="req-dark-mode",
            title="Dark Mode UI",
            description="Include dark mode.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Include dark mode in settings.",
            evidence_status=EvidenceStatus.VERIFIED,
            evidence_items=[
                EvidenceItem(
                    source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                    quote="Include dark mode in settings.",
                    start_offset=text.index("Include dark mode in settings."),
                    end_offset=text.index("Include dark mode in settings.") + len("Include dark mode in settings."),
                    verification_status=EvidenceStatus.VERIFIED,
                )
            ],
        ),
    ]
    candidate = [
        ExtractedConflictCandidate(
            id="c-attr",
            title="Payment Contradiction",
            involved_requirement_ids=["req-no-pay", "req-dark-mode"],  # omits req-upi, adds unrelated req-dark-mode!
            proposed_relationship=ConflictRelationship.CONTRADICTION,
            explanation="Payment rules conflict.",
            evidence_passages=[
                ExtractedConflictEvidenceCandidate(quote="Checkout accepts no online payments."),
                ExtractedConflictEvidenceCandidate(quote="Checkout must accept UPI."),
            ],
        )
    ]

    outcome = analyze_conflicts({EvidenceSourceId.ORIGINAL_REQUEST.value: text}, reqs, candidate_conflicts=candidate)
    assert len(outcome.conflicts) == 1
    assert set(outcome.conflicts[0].involved_requirement_ids) == {"req-no-pay", "req-upi"}
    assert "req-dark-mode" not in outcome.conflicts[0].involved_requirement_ids
    assert any("Ignored unverified requirement association 'req-dark-mode'" in w for w in outcome.warnings)
    by_id = {r.id: r for r in outcome.requirements}
    assert by_id["req-no-pay"].status == RequirementStatus.UNCLEAR
    assert by_id["req-upi"].status == RequirementStatus.UNCLEAR
    assert by_id["req-dark-mode"].status == RequirementStatus.CONFIRMED


def test_inclusive_threshold_overlap_reviewed_budget_all_pairs_and_invalid_source_key_rejected() -> None:
    """Minors 485, 911-912, 401: Inclusive threshold boundaries, order-independent budget pairs, and source key checks."""
    # Minor 485: at least $200 vs <= $200 shares boundary $200 (not cleanly disjoint -> CONDITIONAL_OVERLAP)
    inclusive_text = "Shipping is free for orders at least $200. Shipping costs $15 for orders <= $200."
    inclusive_outcome = analyze_conflicts({EvidenceSourceId.ORIGINAL_REQUEST.value: inclusive_text}, [])
    assert len(inclusive_outcome.conflicts) == 1
    assert inclusive_outcome.conflicts[0].relationship == ConflictRelationship.CONDITIONAL_OVERLAP

    # Strictly partitioned $200 threshold remains cleanly disjoint (0 conflicts)
    strict_text = "Shipping is free for orders at least $200. Shipping costs $15 for orders below $200."
    assert analyze_conflicts({EvidenceSourceId.ORIGINAL_REQUEST.value: strict_text}, []).conflicts == []

    # Minor 911-912: "$10,000 cap" [0, 10000] stays compatible with $3,000 and $6,000, while pair (1, 2) detects $3k vs $6k
    budget_text = "Total budget cap is $10,000. Target MVP budget is $3,000. Alternate budget is $6,000."
    budget_outcome = analyze_conflicts({EvidenceSourceId.ORIGINAL_REQUEST.value: budget_text}, [])
    assert len(budget_outcome.conflicts) == 1
    budget_conflict = budget_outcome.conflicts[0]
    assert budget_conflict.relationship == ConflictRelationship.CONTRADICTION
    budget_quotes = [ev.quote for ev in budget_conflict.evidence_items]
    assert any("$3,000" in q for q in budget_quotes)
    assert any("$6,000" in q for q in budget_quotes)
    assert all("$10,000" not in q for q in budget_quotes)

    # Minor 401: Unsupported source key fails explicitly upfront
    with pytest.raises(ValueError, match="Unsupported evidence source key"):
        analyze_conflicts({"unknown_source": "Some request text."}, [])


def _req_with_span(
    req_id: str,
    title: str,
    text: str,
    quote: str,
    category: str = "budget",
) -> RequirementItem:
    start = text.index(quote)
    return RequirementItem(
        id=req_id,
        title=title,
        description=quote,
        status=RequirementStatus.CONFIRMED,
        evidence_quote=quote,
        evidence_status=EvidenceStatus.VERIFIED,
        evidence_items=[
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote=quote,
                start_offset=start,
                end_offset=start + len(quote),
                verification_status=EvidenceStatus.VERIFIED,
            )
        ],
    )


def test_compatible_budget_constraints_with_only_never_exclusively_produce_no_conflict_or_downgrade() -> None:
    """Compatible overlapping budgets with only/never/exclusively never trigger conflicts or CONFIRMED downgrades."""
    scenarios = [
        (
            "Total budget cap is $10,000. Phase 1 budget is $8,000 only.",
            "Total budget cap is $10,000.",
            "Phase 1 budget is $8,000 only.",
        ),
        (
            "Never exceed $10,000 total budget. Phase 1 budget is $8,000 exclusively.",
            "Never exceed $10,000 total budget.",
            "Phase 1 budget is $8,000 exclusively.",
        ),
    ]
    for text, q_cap, q_p1 in scenarios:
        req_cap = _req_with_span("req-cap", "Total Budget Cap", text, q_cap)
        req_p1 = _req_with_span("req-p1", "Phase 1 Budget", text, q_p1)
        for proposed in (ConflictRelationship.CONTRADICTION, ConflictRelationship.POSSIBLE_CONFLICT):
            candidate = ExtractedConflictCandidate(
                id="c-compat-budget",
                title="Budget Constraint Tension",
                involved_requirement_ids=["req-cap", "req-p1"],
                proposed_relationship=proposed,
                explanation="Potential budget limit mismatch.",
                evidence_passages=[
                    ExtractedConflictEvidenceCandidate(
                        source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                        quote=q_cap,
                    ),
                    ExtractedConflictEvidenceCandidate(
                        source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                        quote=q_p1,
                    ),
                ],
                clarification_question="Does $8,000 fit under the $10,000 cap?",
            )
            outcome = analyze_conflicts(
                {EvidenceSourceId.ORIGINAL_REQUEST.value: text},
                [req_cap, req_p1],
                candidate_conflicts=[candidate],
                category_by_id={"req-cap": "budget", "req-p1": "budget"},
            )
            assert outcome.conflicts == []
            assert {r.id: r.status for r in outcome.requirements} == {
                "req-cap": RequirementStatus.CONFIRMED,
                "req-p1": RequirementStatus.CONFIRMED,
            }


def test_mixed_compatible_and_incompatible_budget_constraints_keep_real_conflict() -> None:
    """Compatible ($10k cap vs $8k Phase 1) pair must never suppress incompatible ($12k minimum) pair."""
    q_cap = "Total budget cap: $10,000."
    q_p1 = "Phase 1 budget: $8,000 only."
    q_p2 = "Another phase budget: minimum $12,000."
    text = f"{q_cap} {q_p1} {q_p2}"

    req_cap = _req_with_span("req-cap", "Total Budget Cap", text, q_cap)
    req_p1 = _req_with_span("req-p1", "Phase 1 Budget", text, q_p1)
    req_p2 = _req_with_span("req-p2", "Another Phase Budget", text, q_p2)

    # Case 1: Gemini submits a false candidate for the compatible pair, while the 3rd constraint clashes.
    false_compat_cand = ExtractedConflictCandidate(
        id="c-false-compat",
        title="Cap vs Phase 1",
        involved_requirement_ids=["req-cap", "req-p1"],
        proposed_relationship=ConflictRelationship.POSSIBLE_CONFLICT,
        explanation="Phase 1 mentions $8,000 only.",
        evidence_passages=[
            ExtractedConflictEvidenceCandidate(source_id=EvidenceSourceId.ORIGINAL_REQUEST, quote=q_cap),
            ExtractedConflictEvidenceCandidate(source_id=EvidenceSourceId.ORIGINAL_REQUEST, quote=q_p1),
        ],
    )
    outcome_split = analyze_conflicts(
        {EvidenceSourceId.ORIGINAL_REQUEST.value: text},
        [req_cap, req_p1, req_p2],
        candidate_conflicts=[false_compat_cand],
        category_by_id={"req-cap": "budget", "req-p1": "budget", "req-p2": "budget"},
    )
    assert len(outcome_split.conflicts) == 1
    c_real = outcome_split.conflicts[0]
    assert c_real.relationship == ConflictRelationship.CONTRADICTION
    assert c_real.resolution_status == ConflictResolutionStatus.UNRESOLVED
    assert any("$12,000" in ev.quote for ev in c_real.evidence_items)
    split_statuses = {r.id: r.status for r in outcome_split.requirements}
    assert split_statuses["req-cap"] == RequirementStatus.UNCLEAR
    assert split_statuses["req-p2"] == RequirementStatus.UNCLEAR
    assert split_statuses["req-p1"] == RequirementStatus.CONFIRMED

    # Case 2: Gemini bundles all three quotes (compatible pair + incompatible 3rd quote) in one candidate.
    bundled_cand = ExtractedConflictCandidate(
        id="c-bundled",
        title="Combined Budget Constraints",
        involved_requirement_ids=["req-cap", "req-p1", "req-p2"],
        proposed_relationship=ConflictRelationship.POSSIBLE_CONFLICT,
        explanation="Combined budget constraints exceed the $10,000 cap.",
        evidence_passages=[
            ExtractedConflictEvidenceCandidate(source_id=EvidenceSourceId.ORIGINAL_REQUEST, quote=q_cap),
            ExtractedConflictEvidenceCandidate(source_id=EvidenceSourceId.ORIGINAL_REQUEST, quote=q_p1),
            ExtractedConflictEvidenceCandidate(source_id=EvidenceSourceId.ORIGINAL_REQUEST, quote=q_p2),
        ],
    )
    outcome_bundled = analyze_conflicts(
        {EvidenceSourceId.ORIGINAL_REQUEST.value: text},
        [req_cap, req_p1, req_p2],
        candidate_conflicts=[bundled_cand],
        category_by_id={"req-cap": "budget", "req-p1": "budget", "req-p2": "budget"},
    )
    assert len(outcome_bundled.conflicts) >= 1
    assert any(
        c.relationship == ConflictRelationship.CONTRADICTION
        and any("$12,000" in ev.quote for ev in c.evidence_items)
        for c in outcome_bundled.conflicts
    )

    # Case 3: Compatible pair placed before Total budget cap still preserves real conflict against $12k.
    reordered_text = f"{q_p1} {q_cap} {q_p2}"
    r_p1 = _req_with_span("req-p1", "Phase 1 Budget", reordered_text, q_p1)
    r_cap = _req_with_span("req-cap", "Total Budget Cap", reordered_text, q_cap)
    r_p2 = _req_with_span("req-p2", "Another Phase Budget", reordered_text, q_p2)
    outcome_reordered = analyze_conflicts(
        {EvidenceSourceId.ORIGINAL_REQUEST.value: reordered_text},
        [r_p1, r_cap, r_p2],
        category_by_id={"req-p1": "budget", "req-cap": "budget", "req-p2": "budget"},
    )
    assert any(
        c.relationship == ConflictRelationship.CONTRADICTION
        and c.resolution_status == ConflictResolutionStatus.UNRESOLVED
        and any("$12,000" in ev.quote for ev in c.evidence_items)
        for c in outcome_reordered.conflicts
    )
    reordered_statuses = {r.id: r.status for r in outcome_reordered.requirements}
    assert reordered_statuses["req-cap"] == RequirementStatus.UNCLEAR
    assert reordered_statuses["req-p2"] == RequirementStatus.UNCLEAR
    assert reordered_statuses["req-p1"] == RequirementStatus.CONFIRMED


def test_is_mutually_exclusive_possible_conflict_false_for_compatible_budgets_with_cue_words() -> None:
    """Direct guard: compatible budgets with cue words return False; mixed incompatible triplets stay True."""
    compat_conflict = ConflictItem(
        conflict_id="c-compat",
        title="Compatible Budget Cue Words",
        involved_requirement_ids=["req-cap", "req-p1"],
        relationship=ConflictRelationship.POSSIBLE_CONFLICT,
        explanation="Compatible budget bounds.",
        evidence_items=[
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="Total budget cap is $10,000.",
                start_offset=0,
                end_offset=28,
            ),
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="Phase 1 budget is $8,000 only.",
                start_offset=29,
                end_offset=59,
            ),
        ],
        resolution_status=ConflictResolutionStatus.NEEDS_REVIEW,
    )
    never_excl_conflict = ConflictItem(
        conflict_id="c-compat-never",
        title="Compatible Never Exceed Bound",
        involved_requirement_ids=["req-cap", "req-p1"],
        relationship=ConflictRelationship.POSSIBLE_CONFLICT,
        explanation="Compatible never-exceed bound.",
        evidence_items=[
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="Never exceed $10,000 total budget.",
                start_offset=0,
                end_offset=34,
            ),
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="Phase 1 budget is $8,000 exclusively.",
                start_offset=35,
                end_offset=72,
            ),
        ],
        resolution_status=ConflictResolutionStatus.NEEDS_REVIEW,
    )
    mixed_incompatible_conflict = ConflictItem(
        conflict_id="c-mixed-incompat",
        title="Mixed Incompatible Third Budget",
        involved_requirement_ids=["req-cap", "req-p1", "req-p2"],
        relationship=ConflictRelationship.POSSIBLE_CONFLICT,
        explanation="Third constraint breaches cap.",
        evidence_items=[
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="Total budget cap: $10,000.",
                start_offset=0,
                end_offset=26,
            ),
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="Phase 1 budget: $8,000 only.",
                start_offset=27,
                end_offset=55,
            ),
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="Another phase budget: minimum $12,000.",
                start_offset=56,
                end_offset=94,
            ),
        ],
        resolution_status=ConflictResolutionStatus.NEEDS_REVIEW,
    )

    assert _is_mutually_exclusive_possible_conflict(compat_conflict) is False
    assert _is_mutually_exclusive_possible_conflict(never_excl_conflict) is False
    assert _is_mutually_exclusive_possible_conflict(mixed_incompatible_conflict) is True


def test_has_disjoint_candidate_budgets_respects_currency_comparability() -> None:
    """Different explicit currencies are marked non-comparable rather than falsely compatible."""
    assert _has_disjoint_candidate_budgets(
        ["Total budget cap is $10,000.", "Phase 1 budget is INR 8,000 only."]
    ) == (False, False)
    assert _has_disjoint_candidate_budgets(
        ["Total budget cap is $10,000.", "Phase 1 budget is $8,000 only."]
    ) == (True, False)
    assert _has_disjoint_candidate_budgets(
        [
            "Total budget cap: $10,000.",
            "Phase 1 budget: $8,000 only.",
            "Another phase budget: minimum $12,000.",
        ]
    ) == (True, True)


def test_incompatible_budget_positive_controls_still_detect_contradiction() -> None:
    """Positive control: genuinely disjoint budget bounds still emit CONTRADICTION without Gemini candidates."""
    text = "Maximum budget is $5,000. Minimum Phase 1 budget is $8,000."
    req_max = _req_with_span("req-max", "Max Budget", text, "Maximum budget is $5,000.")
    req_min = _req_with_span("req-min", "Min Phase 1 Budget", text, "Minimum Phase 1 budget is $8,000.")

    outcome = analyze_conflicts(
        {EvidenceSourceId.ORIGINAL_REQUEST.value: text},
        [req_max, req_min],
        category_by_id={"req-max": "budget", "req-min": "budget"},
    )
    assert len(outcome.conflicts) == 1
    assert outcome.conflicts[0].relationship == ConflictRelationship.CONTRADICTION
    assert outcome.conflicts[0].resolution_status == ConflictResolutionStatus.UNRESOLVED
    assert {r.id: r.status for r in outcome.requirements} == {
        "req-max": RequirementStatus.UNCLEAR,
        "req-min": RequirementStatus.UNCLEAR,
    }


def test_decimal_shipping_thresholds_preserve_fractional_overlap() -> None:
    """Wave 3 (#1): Decimal thresholds like $10.10 vs $10.90 retain overlapping interval instead of int truncation."""
    from app.services.conflict_analyzer import _is_cleanly_disjoint_rules

    assert (
        _is_cleanly_disjoint_rules(
            ["Free shipping above $10.10.", "Shipping costs $5 below $10.90."]
        )
        is False
    )
    assert (
        _is_cleanly_disjoint_rules(
            ["Free shipping above $50.25.", "Shipping costs $5 below $50.25."]
        )
        is True
    )

    overlap_text = "Free shipping above $10.10. Shipping costs $5 below $10.90."
    outcome = analyze_conflicts({EvidenceSourceId.ORIGINAL_REQUEST.value: overlap_text}, [])
    assert len(outcome.conflicts) == 1
    assert outcome.conflicts[0].relationship == ConflictRelationship.CONDITIONAL_OVERLAP


def test_zero_dollar_shipping_treated_as_free_not_contradiction() -> None:
    """Wave 3 (#2): $0 shipping charge agrees with universal free shipping while positive charges still conflict."""
    free_zero = "Shipping is free for all orders. Shipping costs $0 for all orders."
    req_free = _req_with_span("r-free", "Free Shipping", free_zero, "Shipping is free for all orders.")
    req_zero = _req_with_span("r-zero", "Zero Shipping Fee", free_zero, "Shipping costs $0 for all orders.")
    zero_out = analyze_conflicts(
        {EvidenceSourceId.ORIGINAL_REQUEST.value: free_zero},
        [req_free, req_zero],
        category_by_id={"r-free": "delivery_fulfillment", "r-zero": "delivery_fulfillment"},
    )
    assert zero_out.conflicts == []
    assert {r.id: r.status for r in zero_out.requirements} == {
        "r-free": RequirementStatus.CONFIRMED,
        "r-zero": RequirementStatus.CONFIRMED,
    }

    pos_text = "Shipping is free for all orders. Shipping costs $5 for all orders."
    pos_out = analyze_conflicts({EvidenceSourceId.ORIGINAL_REQUEST.value: pos_text}, [])
    assert len(pos_out.conflicts) == 1
    assert pos_out.conflicts[0].relationship == ConflictRelationship.CONTRADICTION


def test_compatible_budgets_do_not_hide_bundled_non_budget_contradiction() -> None:
    """Wave 3 (#3): Identical/compatible budgets in the same passages never suppress Android vs no-Android conflict."""
    p1 = "Budget is $10,000. The website must support Android."
    p2 = "Budget is $10,000. The website must not support Android."
    text = f"{p1} {p2}"
    req_bud = _req_with_span("req-bud", "Project Budget", text, "Budget is $10,000.", category="budget")
    req_and = _req_with_span("req-and", "Android Support", text, "The website must support Android.", category="functional_scope")
    req_no_and = _req_with_span("req-no-and", "Exclude Android", text, "The website must not support Android.", category="functional_scope")

    for proposed in (ConflictRelationship.POSSIBLE_CONFLICT, ConflictRelationship.CONTRADICTION):
        candidate = ExtractedConflictCandidate(
            id="c-android",
            title="Android Support Conflict",
            involved_requirement_ids=["req-and", "req-no-and"],
            proposed_relationship=proposed,
            explanation="Passages disagree on Android support.",
            evidence_passages=[
                ExtractedConflictEvidenceCandidate(quote=p1),
                ExtractedConflictEvidenceCandidate(quote=p2),
            ],
        )
        outcome = analyze_conflicts(
            {EvidenceSourceId.ORIGINAL_REQUEST.value: text},
            [req_bud, req_and, req_no_and],
            candidate_conflicts=[candidate],
            category_by_id={"req-bud": "budget"},
        )
        assert len(outcome.conflicts) == 1
        statuses = {r.id: r.status for r in outcome.requirements}
        assert statuses["req-and"] == RequirementStatus.UNCLEAR
        assert statuses["req-no-and"] == RequirementStatus.UNCLEAR
        assert statuses["req-bud"] == RequirementStatus.CONFIRMED


def test_resolve_overlap_counts_distinct_existing_spans_before_superseding() -> None:
    """Wave 3 (#4): Two sub-spans hitting only one passage never supersede a 2-passage existing conflict."""
    from app.services.conflict_analyzer import _resolve_overlap_with_existing

    p1 = "Free shipping above $50, and shipping costs $5 below $50."
    p2 = "No physical delivery for gift cards."
    text = f"{p1} {p2}"
    ev_p1 = EvidenceItem(
        source_id=EvidenceSourceId.ORIGINAL_REQUEST,
        quote=p1,
        start_offset=0,
        end_offset=len(p1),
        verification_status=EvidenceStatus.VERIFIED,
    )
    ev_p2 = EvidenceItem(
        source_id=EvidenceSourceId.ORIGINAL_REQUEST,
        quote=p2,
        start_offset=text.index(p2),
        end_offset=text.index(p2) + len(p2),
        verification_status=EvidenceStatus.VERIFIED,
    )
    existing = ConflictItem(
        conflict_id="c-existing",
        title="Shipping & Gift Card Rule Tension",
        involved_requirement_ids=[],
        relationship=ConflictRelationship.POSSIBLE_CONFLICT,
        explanation="Shipping thresholds plus gift card rule.",
        evidence_items=[ev_p1, ev_p2],
        resolution_status=ConflictResolutionStatus.NEEDS_REVIEW,
    )
    sub_a = EvidenceItem(
        source_id=EvidenceSourceId.ORIGINAL_REQUEST,
        quote="Free shipping above $50",
        start_offset=0,
        end_offset=len("Free shipping above $50"),
        verification_status=EvidenceStatus.VERIFIED,
    )
    sub_b = EvidenceItem(
        source_id=EvidenceSourceId.ORIGINAL_REQUEST,
        quote="shipping costs $5 below $50",
        start_offset=p1.index("shipping costs $5 below $50"),
        end_offset=p1.index("shipping costs $5 below $50") + len("shipping costs $5 below $50"),
        verification_status=EvidenceStatus.VERIFIED,
    )

    should_suppress, weaker = _resolve_overlap_with_existing(
        [sub_a, sub_b],
        [existing],
        ConflictRelationship.CONTRADICTION,
    )
    assert (should_suppress, weaker) == (False, [])

    # Genuine overlap matching both distinct existing spans STILL upgrades
    should_suppress_2, weaker_2 = _resolve_overlap_with_existing(
        [sub_a, ev_p2],
        [existing],
        ConflictRelationship.CONTRADICTION,
    )
    assert (should_suppress_2, weaker_2) == (False, ["c-existing"])


def test_timeline_ranges_parse_bounds_and_stay_compatible_when_overlapping() -> None:
    """Wave 3 (#5): 'Launch in 2 to 4 weeks.' [14, 28] is compatible with 'Launch in 2 weeks.' while 6w contradicts."""
    compat_text = "Launch in 2 to 4 weeks. Target launch in 2 weeks."
    req_range = _req_with_span("req-range", "2-4 Week Window", compat_text, "Launch in 2 to 4 weeks.", category="timeline_constraints")
    req_fixed = _req_with_span("req-2w", "2-Week Launch", compat_text, "Target launch in 2 weeks.", category="timeline_constraints")

    compat_out = analyze_conflicts(
        {EvidenceSourceId.ORIGINAL_REQUEST.value: compat_text},
        [req_range, req_fixed],
        category_by_id={"req-range": "timeline_constraints", "req-2w": "timeline_constraints"},
    )
    assert compat_out.conflicts == []
    assert {r.id: r.status for r in compat_out.requirements} == {
        "req-range": RequirementStatus.CONFIRMED,
        "req-2w": RequirementStatus.CONFIRMED,
    }

    incompat_text = "Launch in 2 to 4 weeks. Final launch in 6 weeks."
    incompat_out = analyze_conflicts({EvidenceSourceId.ORIGINAL_REQUEST.value: incompat_text}, [])
    assert len(incompat_out.conflicts) == 1
    assert incompat_out.conflicts[0].relationship == ConflictRelationship.CONTRADICTION


def test_proposition_aware_attribution_keeps_wishlist_confirmed_and_links_non_overlapping_card_payment() -> None:
    """Wave 3 (#6, Arch #1): Bundled passage protects wishlist while attributing and downgrading disjoint card payments."""
    text = (
        "Accept credit cards and provide wishlist. "
        "Support online payments via card. "
        "No online payments allowed. "
        "Customers may pay via Cash on Delivery."
    )
    req_wish = _req_with_span("req-wish", "Product Wishlist", text, "provide wishlist", category="functional_scope")
    req_card = _req_with_span("req-card", "Online Card Payments", text, "Support online payments via card.", category="payments")
    req_nopay = _req_with_span("req-nopay", "No Online Payments", text, "No online payments allowed.", category="payments")
    req_cod = _req_with_span("req-cod", "Cash on Delivery", text, "Customers may pay via Cash on Delivery.", category="payments")

    candidate = ExtractedConflictCandidate(
        id="c-arch1",
        title="Online Payment Contradiction",
        involved_requirement_ids=["req-wish", "req-nopay"],
        proposed_relationship=ConflictRelationship.CONTRADICTION,
        explanation="Store forbids online payments despite card acceptance rules.",
        evidence_passages=[
            ExtractedConflictEvidenceCandidate(quote="Accept credit cards and provide wishlist."),
            ExtractedConflictEvidenceCandidate(quote="No online payments allowed."),
        ],
    )
    outcome = analyze_conflicts(
        {EvidenceSourceId.ORIGINAL_REQUEST.value: text},
        [req_wish, req_card, req_nopay, req_cod],
        candidate_conflicts=[candidate],
        category_by_id={
            "req-wish": "functional_scope",
            "req-card": "payments",
            "req-nopay": "payments",
            "req-cod": "payments",
        },
    )
    assert len(outcome.conflicts) == 1
    involved = set(outcome.conflicts[0].involved_requirement_ids)
    assert {"req-card", "req-nopay"} <= involved
    assert "req-wish" not in involved
    assert "req-cod" not in involved
    assert any("Ignored unverified requirement association 'req-wish'" in w for w in outcome.warnings)

    statuses = {r.id: r.status for r in outcome.requirements}
    assert statuses["req-wish"] == RequirementStatus.CONFIRMED
    assert statuses["req-cod"] == RequirementStatus.CONFIRMED
    assert statuses["req-card"] == RequirementStatus.UNCLEAR
    assert statuses["req-nopay"] == RequirementStatus.UNCLEAR


def test_negated_and_nested_payment_quotations_never_create_false_contradiction() -> None:
    """Wave 3 (#7, Arch #2): Nested or negated payment quotes never turn a single policy into a contradiction."""
    text = "The store will not support online payments or accept UPI. Build a brochure site."
    req_nopay = _req_with_span(
        "req-nopay",
        "No Online Payments",
        text,
        "The store will not support online payments or accept UPI.",
        category="payments",
    )
    req_brochure = _req_with_span(
        "req-brochure",
        "Brochure Site",
        text,
        "Build a brochure site.",
        category="functional_scope",
    )

    bad_candidates = [
        ExtractedConflictCandidate(
            id="c-nested-only",
            title="Nested Self Contradiction",
            involved_requirement_ids=["req-nopay"],
            proposed_relationship=ConflictRelationship.CONTRADICTION,
            explanation="Nested UPI phrase vs outer negation.",
            evidence_passages=[
                ExtractedConflictEvidenceCandidate(quote="The store will not support online payments or accept UPI."),
                ExtractedConflictEvidenceCandidate(quote="accept UPI"),
            ],
        ),
        ExtractedConflictCandidate(
            id="c-nested-plus-unrelated",
            title="Nested Plus Brochure",
            involved_requirement_ids=["req-nopay", "req-brochure"],
            proposed_relationship=ConflictRelationship.CONTRADICTION,
            explanation="Negated UPI combined with brochure quote.",
            evidence_passages=[
                ExtractedConflictEvidenceCandidate(quote="The store will not support online payments or accept UPI."),
                ExtractedConflictEvidenceCandidate(quote="accept UPI"),
                ExtractedConflictEvidenceCandidate(quote="Build a brochure site."),
            ],
        ),
        ExtractedConflictCandidate(
            id="c-negated-plus-brochure",
            title="Negated Plus Brochure",
            involved_requirement_ids=["req-nopay", "req-brochure"],
            proposed_relationship=ConflictRelationship.CONTRADICTION,
            explanation="Joined polarity check on single negated rule.",
            evidence_passages=[
                ExtractedConflictEvidenceCandidate(quote="The store will not support online payments or accept UPI."),
                ExtractedConflictEvidenceCandidate(quote="Build a brochure site."),
            ],
        ),
    ]

    for cand in bad_candidates:
        outcome = analyze_conflicts(
            {EvidenceSourceId.ORIGINAL_REQUEST.value: text},
            [req_nopay, req_brochure],
            candidate_conflicts=[cand],
            category_by_id={"req-nopay": "payments", "req-brochure": "functional_scope"},
        )
        assert outcome.conflicts == []
        assert {r.id: r.status for r in outcome.requirements} == {
            "req-nopay": RequirementStatus.CONFIRMED,
            "req-brochure": RequirementStatus.CONFIRMED,
        }

    # Positive control: genuinely opposing separate affirmative UPI vs online-payment exclusion
    pos_text = "The store will not support online payments. Checkout must accept UPI."
    pos_out = analyze_conflicts({EvidenceSourceId.ORIGINAL_REQUEST.value: pos_text}, [])
    assert len(pos_out.conflicts) == 1
    assert pos_out.conflicts[0].relationship == ConflictRelationship.CONTRADICTION


def test_three_same_scope_incompatible_budgets_all_attributed_without_early_break() -> None:
    """Wave 3 (#8): All incompatible project budget figures are attributed rather than stopping at the first pair."""
    q1 = "Project budget is $3,000."
    q2 = "Allocated budget is $8,000."
    q3 = "Minimum project budget is $15,000."
    text = f"{q1} {q2} {q3}"
    reqs = [
        _req_with_span("req-b1", "Budget Option 1", text, q1),
        _req_with_span("req-b2", "Budget Option 2", text, q2),
        _req_with_span("req-b3", "Budget Option 3", text, q3),
    ]

    outcome = analyze_conflicts(
        {EvidenceSourceId.ORIGINAL_REQUEST.value: text},
        reqs,
        category_by_id={r.id: "budget" for r in reqs},
    )
    assert len(outcome.conflicts) == 1
    c = outcome.conflicts[0]
    assert c.relationship == ConflictRelationship.CONTRADICTION
    assert set(c.involved_requirement_ids) == {"req-b1", "req-b2", "req-b3"}
    assert {r.id: r.status for r in outcome.requirements} == {
        "req-b1": RequirementStatus.UNCLEAR,
        "req-b2": RequirementStatus.UNCLEAR,
        "req-b3": RequirementStatus.UNCLEAR,
    }


def test_conditional_cod_threshold_and_pre_resolved_supersession_and_previous_stage() -> None:
    """Conditional COD classifies as CONDITIONAL_OVERLAP, pre-resolved overrides stay resolved, and stage-2 evidence participates."""
    orig = "Build an e-commerce store that supports online payments and cash on delivery."
    cond_clar = "Cash on delivery should remain available only for orders below ₹2,000."
    req_cod = RequirementItem(
        id="req-cod",
        title="Conditional Cash on Delivery",
        description="Cash on delivery for orders below ₹2,000.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="cash on delivery",
        evidence_status=EvidenceStatus.VERIFIED,
        evidence_items=[
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="cash on delivery",
                start_offset=59,
                end_offset=75,
                verification_status=EvidenceStatus.VERIFIED,
            ),
            EvidenceItem(
                source_id=EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE,
                quote=cond_clar,
                start_offset=0,
                end_offset=len(cond_clar),
                verification_status=EvidenceStatus.VERIFIED,
            ),
        ],
    )
    cond_cand = ExtractedConflictCandidate(
        id="cand-cod-cond",
        title="COD Order Threshold Rule",
        involved_requirement_ids=["req-cod"],
        proposed_relationship=ConflictRelationship.CONTRADICTION,
        explanation="Clarification narrows COD to orders below ₹2,000.",
        evidence_passages=[
            ExtractedConflictEvidenceCandidate(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="cash on delivery",
            ),
            ExtractedConflictEvidenceCandidate(
                source_id=EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE,
                quote=cond_clar,
            ),
        ],
    )
    cond_outcome = analyze_conflicts(
        {
            EvidenceSourceId.ORIGINAL_REQUEST.value: orig,
            EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value: cond_clar,
        },
        [req_cod],
        candidate_conflicts=[cond_cand],
    )
    assert len(cond_outcome.conflicts) == 1
    assert cond_outcome.conflicts[0].relationship == ConflictRelationship.CONDITIONAL_OVERLAP
    assert cond_outcome.conflicts[0].resolution_status == ConflictResolutionStatus.NEEDS_REVIEW
    assert cond_outcome.requirements[0].status == RequirementStatus.CONFIRMED

    # Explicit supersession passed via pre_resolved_conflicts suppresses duplicate UNRESOLVED contradictions
    excl_clar = "We have decided not to offer cash on delivery. Customers must pay online only."
    req_online = RequirementItem(
        id="req-online",
        title="Online Payments",
        description="Customers pay online.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="online payments",
        evidence_status=EvidenceStatus.VERIFIED,
        evidence_items=[
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="online payments",
                start_offset=39,
                end_offset=54,
                verification_status=EvidenceStatus.VERIFIED,
            )
        ],
    )
    pre_resolved = ConflictItem(
        conflict_id="conf-cod-override",
        title="Cash on Delivery Removed by Clarification",
        involved_requirement_ids=["req-online"],
        relationship=ConflictRelationship.CONTRADICTION,
        explanation="Resolved in favor of online payments only.",
        evidence_items=[
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="cash on delivery",
                start_offset=59,
                end_offset=75,
                verification_status=EvidenceStatus.VERIFIED,
            ),
            EvidenceItem(
                source_id=EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE,
                quote="We have decided not to offer cash on delivery.",
                start_offset=0,
                end_offset=46,
                verification_status=EvidenceStatus.VERIFIED,
            ),
        ],
        resolution_status=ConflictResolutionStatus.RESOLVED,
    )
    resolved_outcome = analyze_conflicts(
        {
            EvidenceSourceId.ORIGINAL_REQUEST.value: orig,
            EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value: excl_clar,
        },
        [req_online],
        candidate_conflicts=[
            ExtractedConflictCandidate(
                id="dup-cand",
                title="Duplicate COD conflict",
                involved_requirement_ids=["req-online"],
                proposed_relationship=ConflictRelationship.CONTRADICTION,
                explanation="Duplicate warning.",
                evidence_passages=[
                    ExtractedConflictEvidenceCandidate(source_id=EvidenceSourceId.ORIGINAL_REQUEST, quote="cash on delivery"),
                    ExtractedConflictEvidenceCandidate(source_id=EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE, quote="We have decided not to offer cash on delivery."),
                ],
            )
        ],
        pre_resolved_conflicts=[pre_resolved],
    )
    assert len(resolved_outcome.conflicts) == 1
    assert resolved_outcome.conflicts[0].resolution_status == ConflictResolutionStatus.RESOLVED
    assert resolved_outcome.requirements[0].status == RequirementStatus.CONFIRMED

    # Cross-stage PREVIOUS_ACCEPTED_STAGE vs LATEST_CLARIFICATION_RESPONSE deterministic conflict detection
    req_aws_stage2 = RequirementItem(
        id="req-host",
        title="Cloud Hosting",
        description="Host on AWS.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="Host on AWS",
        evidence_status=EvidenceStatus.VERIFIED,
        evidence_items=[
            EvidenceItem(
                source_id=EvidenceSourceId.PREVIOUS_ACCEPTED_STAGE,
                quote="Host on AWS",
                start_offset=0,
                end_offset=11,
                verification_status=EvidenceStatus.VERIFIED,
            )
        ],
    )
    cross_stage_out = analyze_conflicts(
        {
            EvidenceSourceId.ORIGINAL_REQUEST.value: "Build an internal portal.",
            EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value: "Strictly on-premise servers only.",
        },
        [req_aws_stage2],
        category_by_id={"req-host": "infrastructure_hosting"},
    )
    assert len(cross_stage_out.conflicts) == 1
    assert cross_stage_out.conflicts[0].relationship == ConflictRelationship.CONTRADICTION
    assert cross_stage_out.conflicts[0].resolution_status == ConflictResolutionStatus.UNRESOLVED
    assert cross_stage_out.requirements[0].status == RequirementStatus.UNCLEAR
