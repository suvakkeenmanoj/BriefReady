"""Tests for Round 2 Pydantic schemas and evidence invariants."""

from pydantic import ValidationError
import pytest

from app.core.config import Settings
from app.main import get_max_body_bytes_for_path
from app.schemas import (
    AnalysisRequest,
    AnalysisResponse,
    ClarificationQuestion,
    ClarificationResolutionStatus,
    ClarificationSummary,
    ClarifyRequest,
    DecisionOwner,
    DeliverableItem,
    EvidenceItem,
    EvidenceSourceId,
    EvidenceStatus,
    ExtractedClarificationPayload,
    ExtractedRequirementCandidate,
    ImpactFactorScores,
    ImpactLevel,
    PrioritizedDecision,
    ProjectBrief,
    QuestionResolutionRecord,
    ReclassificationRequest,
    ReclassifyApiRequest,
    RequirementChangeRecord,
    RequirementChangeStatus,
    RequirementItem,
    RequirementStatus,
)


def test_analysis_request_preserves_original_text_verbatim() -> None:
    """Valid client_request keeps leading/trailing spaces and newlines intact."""
    raw = "  Need a booking website for our clinic.\nKeep it fast.  "
    req = AnalysisRequest(client_request=raw)

    assert req.client_request == raw


@pytest.mark.parametrize(
    "invalid_input",
    [
        "",
        "     \n\t  ",
        "too short",
        "a\x00bcdefghijkl",
        "\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c",
        "x" * 15001,
    ],
)
def test_analysis_request_rejects_empty_malformed_and_oversized_inputs(invalid_input: str) -> None:
    """Empty, whitespace-only, null-byte, control-only, short, or oversized inputs fail."""
    with pytest.raises(ValidationError):
        AnalysisRequest(client_request=invalid_input)


def test_confirmed_requirement_requires_verified_evidence_quote() -> None:
    """CONFIRMED requirements reject missing or unsupported evidence."""
    valid = RequirementItem(
        id="req-1",
        title="Clinic booking form",
        description="Build an online appointment booking form.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="Need a booking website for our clinic.",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    assert valid.status == RequirementStatus.CONFIRMED

    with pytest.raises(ValidationError, match="Confirmed requirements"):
        RequirementItem(
            id="req-2",
            title="Payment gateway",
            description="Integrate Stripe.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote=None,
            evidence_status=EvidenceStatus.UNSUPPORTED,
        )

    with pytest.raises(ValidationError, match="Confirmed requirements"):
        RequirementItem(
            id="req-3",
            title="Payment gateway",
            description="Integrate Stripe.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Use Stripe",
            evidence_status=EvidenceStatus.UNSUPPORTED,
        )


def test_missing_requirement_forbids_fabricated_quotations() -> None:
    """MISSING requirements cannot carry any source quotation."""
    valid_missing = RequirementItem(
        id="req-m1",
        title="Hosting preference",
        description="Client did not specify where the app will be hosted.",
        status=RequirementStatus.MISSING,
        evidence_quote=None,
        evidence_status=EvidenceStatus.NOT_APPLICABLE,
    )
    assert valid_missing.evidence_quote is None

    with pytest.raises(ValidationError, match="Missing requirements"):
        RequirementItem(
            id="req-m2",
            title="Hosting preference",
            description="Hosting is missing.",
            status=RequirementStatus.MISSING,
            evidence_quote="Host on AWS",
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        )

    with pytest.raises(ValidationError, match="Missing requirements"):
        RequirementItem(
            id="req-m3",
            title="Hosting preference",
            description="Hosting is missing.",
            status=RequirementStatus.MISSING,
            evidence_quote=None,
            evidence_status=EvidenceStatus.VERIFIED,
        )


def test_unclear_requirement_blocks_attaching_unsupported_quote() -> None:
    """UNCLEAR items with UNSUPPORTED evidence cannot retain a fabricated quote."""
    with pytest.raises(ValidationError, match="Unsupported evidence quotations"):
        RequirementItem(
            id="req-u1",
            title="Fast loading",
            description="Speed target is subjective.",
            status=RequirementStatus.UNCLEAR,
            evidence_quote="Make it load in 100ms",
            evidence_status=EvidenceStatus.UNSUPPORTED,
        )

    valid_unclear_unsupported = RequirementItem(
        id="req-u2",
        title="Fast loading",
        description="Speed target is subjective.",
        status=RequirementStatus.UNCLEAR,
        evidence_quote=None,
        evidence_status=EvidenceStatus.UNSUPPORTED,
        evidence_note="Quoted text did not match original request.",
    )
    assert valid_unclear_unsupported.evidence_status == EvidenceStatus.UNSUPPORTED


def test_reclassification_blocks_promoting_unsupported_or_missing_to_confirmed() -> None:
    """Manual reclassification must never turn unsupported or missing items into CONFIRMED."""
    unsupported_unclear = RequirementItem(
        id="req-u1",
        title="Modern design",
        description="Design style is vague.",
        status=RequirementStatus.UNCLEAR,
        evidence_quote=None,
        evidence_status=EvidenceStatus.UNSUPPORTED,
    )
    missing_item = RequirementItem(
        id="req-m1",
        title="Budget",
        description="Budget was not stated.",
        status=RequirementStatus.MISSING,
        evidence_quote=None,
        evidence_status=EvidenceStatus.NOT_APPLICABLE,
    )

    with pytest.raises(ValidationError, match="Unsupported or missing evidence"):
        ReclassificationRequest(
            item=unsupported_unclear,
            target_status=RequirementStatus.CONFIRMED,
        )

    with pytest.raises(ValidationError, match="Unsupported or missing evidence"):
        ReclassificationRequest(
            item=missing_item,
            target_status=RequirementStatus.CONFIRMED,
        )


def test_reclassification_allows_verified_evidence_and_clears_quote_for_missing() -> None:
    """Verified UNCLEAR item can become CONFIRMED; moving to MISSING clears quotation."""
    verified_unclear = RequirementItem(
        id="req-u1",
        title="Booking flow",
        description="Needs appointment booking.",
        status=RequirementStatus.UNCLEAR,
        evidence_quote="Need a booking website for our clinic.",
        evidence_status=EvidenceStatus.VERIFIED,
    )

    promoted = ReclassificationRequest(
        item=verified_unclear,
        target_status=RequirementStatus.CONFIRMED,
    ).apply()
    assert promoted.status == RequirementStatus.CONFIRMED
    assert promoted.evidence_quote == "Need a booking website for our clinic."

    downgraded_to_missing = ReclassificationRequest(
        item=promoted,
        target_status=RequirementStatus.MISSING,
    ).apply()
    assert downgraded_to_missing.status == RequirementStatus.MISSING
    assert downgraded_to_missing.evidence_quote is None
    assert downgraded_to_missing.evidence_status == EvidenceStatus.NOT_APPLICABLE


def test_clarification_question_must_reference_unclear_or_missing_and_has_optional_m2_priority() -> None:
    """Clarification questions reject CONFIRMED targets and default M2 impact metadata to None."""
    question = ClarificationQuestion(
        id="q-1",
        question="What appointment slot durations should the booking form support?",
        target_item_id="req-u1",
        target_status=RequirementStatus.UNCLEAR,
    )
    assert question.target_item_id == "req-u1"
    assert question.impact_level is None
    assert question.impact_score is None
    assert question.impact_reason is None
    assert question.risk_if_unresolved is None

    with pytest.raises(ValidationError):
        ClarificationQuestion(
            id="q-2",
            question="Confirm this?",
            target_item_id="req-c1",
            target_status=RequirementStatus.CONFIRMED,  # type: ignore[arg-type]
        )


def test_analysis_response_enforces_cross_references_for_questions_and_deliverables() -> None:
    """Deliverables must come from CONFIRMED items; questions must match item status."""
    confirmed = RequirementItem(
        id="req-1",
        title="Booking page",
        description="Clinic appointment booking page.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="Need a booking website for our clinic.",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    missing = RequirementItem(
        id="req-2",
        title="Launch timeline",
        description="Target launch date not stated.",
        status=RequirementStatus.MISSING,
        evidence_quote=None,
        evidence_status=EvidenceStatus.NOT_APPLICABLE,
    )

    valid_response = AnalysisResponse(
        original_request="Need a booking website for our clinic.",
        requirements=[confirmed, missing],
        clarification_questions=[
            ClarificationQuestion(
                id="q-1",
                question="What is your target launch date?",
                target_item_id="req-2",
                target_status=RequirementStatus.MISSING,
            )
        ],
        project_brief=ProjectBrief(
            summary="Build a clinic appointment booking website.",
            confirmed_scope=["Online clinic booking page"],
            unresolved_decisions=["Launch timeline: [To be confirmed]"],
            deliverables=[
                DeliverableItem(
                    id="del-1",
                    title="Clinic booking page",
                    description="Implement patient appointment booking workflow.",
                    source_requirement_id="req-1",
                )
            ],
            rendered_markdown="# Project Brief\n\n## Confirmed Scope\n- Online clinic booking page",
        ),
    )
    assert len(valid_response.project_brief.deliverables) == 1

    with pytest.raises(ValidationError, match="CONFIRMED requirement"):
        AnalysisResponse(
            original_request="Need a booking website for our clinic.",
            requirements=[confirmed, missing],
            clarification_questions=[],
            project_brief=ProjectBrief(
                summary="Build a clinic appointment booking website.",
                confirmed_scope=[],
                unresolved_decisions=[],
                deliverables=[
                    DeliverableItem(
                        id="del-bad",
                        title="Launch date milestone",
                        description="Should not be a deliverable.",
                        source_requirement_id="req-2",
                    )
                ],
                rendered_markdown="# Project Brief",
            ),
        )


def test_evidence_item_enforces_offset_and_quote_invariants() -> None:
    """EvidenceItem validates verified offset bounds, preserves slice whitespace, and forbids unverified offsets."""
    valid = EvidenceItem(
        source_id=EvidenceSourceId.ORIGINAL_REQUEST,
        quote="  exact slice\n",
        start_offset=2,
        end_offset=15,
        verification_status=EvidenceStatus.VERIFIED,
    )
    assert valid.quote == "  exact slice\n"
    assert valid.source_id == EvidenceSourceId.ORIGINAL_REQUEST

    with pytest.raises(ValidationError):
        EvidenceItem(quote="   \n\t ", start_offset=0, end_offset=5)

    with pytest.raises(ValidationError, match="start_offset < end_offset"):
        EvidenceItem(quote="exact", start_offset=None, end_offset=5)

    with pytest.raises(ValidationError, match="start_offset < end_offset"):
        EvidenceItem(quote="exact", start_offset=5, end_offset=5)

    with pytest.raises(ValidationError, match="start_offset < end_offset"):
        EvidenceItem(quote="exact", start_offset=6, end_offset=3)

    for non_verified in (EvidenceStatus.UNSUPPORTED, EvidenceStatus.NOT_APPLICABLE):
        with pytest.raises(ValidationError, match="must not carry character offsets"):
            EvidenceItem(
                quote="exact",
                start_offset=0,
                end_offset=5,
                verification_status=non_verified,
            )


def test_requirement_item_preserves_legacy_behavior_and_syncs_evidence_items() -> None:
    """Legacy evidence_quote leaves evidence_items empty; non-empty evidence_items syncs cleanly."""
    legacy = RequirementItem(
        id="req-legacy",
        title="Clinic booking",
        description="Online clinic booking.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="booking website for our clinic",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    assert legacy.evidence_items == []

    ev1 = EvidenceItem(
        source_id=EvidenceSourceId.ORIGINAL_REQUEST,
        quote="booking website",
        start_offset=7,
        end_offset=22,
        verification_status=EvidenceStatus.VERIFIED,
    )
    ev2 = EvidenceItem(
        source_id=EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE,
        quote="slot picker",
        start_offset=0,
        end_offset=11,
        verification_status=EvidenceStatus.VERIFIED,
    )
    synced = RequirementItem(
        id="req-multi",
        title="Booking & slots",
        description="Clinic booking and slots.",
        status=RequirementStatus.CONFIRMED,
        evidence_items=[ev1, ev2],
    )
    assert synced.evidence_quote == "booking website"
    assert synced.evidence_status == EvidenceStatus.VERIFIED
    assert len(synced.evidence_items) == 2

    with pytest.raises(ValidationError, match="evidence_quote must match"):
        RequirementItem(
            id="req-mismatch",
            title="Mismatch",
            description="Mismatch quote.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="different quote",
            evidence_status=EvidenceStatus.VERIFIED,
            evidence_items=[ev1],
        )

    with pytest.raises(ValidationError, match="only VERIFIED"):
        RequirementItem(
            id="req-bad-ev",
            title="Unverified item",
            description="Unverified evidence item.",
            status=RequirementStatus.UNCLEAR,
            evidence_items=[
                EvidenceItem(
                    quote="slot picker",
                    verification_status=EvidenceStatus.UNSUPPORTED,
                )
            ],
        )

    with pytest.raises(ValidationError, match="Missing requirements"):
        RequirementItem(
            id="req-missing-ev",
            title="Missing",
            description="Missing item.",
            status=RequirementStatus.MISSING,
            evidence_items=[ev1],
        )


def test_reclassification_propagates_and_clears_evidence_items() -> None:
    """ReclassificationRequest preserves evidence_items on UNCLEAR<->CONFIRMED and clears on MISSING."""
    ev = EvidenceItem(
        source_id=EvidenceSourceId.ORIGINAL_REQUEST,
        quote="booking website",
        start_offset=7,
        end_offset=22,
        verification_status=EvidenceStatus.VERIFIED,
    )
    unclear = RequirementItem(
        id="req-r1",
        title="Booking site",
        description="Online booking.",
        status=RequirementStatus.UNCLEAR,
        evidence_items=[ev],
    )
    confirmed = ReclassificationRequest(
        item=unclear,
        target_status=RequirementStatus.CONFIRMED,
    ).apply()
    assert confirmed.status == RequirementStatus.CONFIRMED
    assert confirmed.evidence_items == [ev]
    assert confirmed.evidence_quote == "booking website"

    missing = ReclassificationRequest(
        item=confirmed,
        target_status=RequirementStatus.MISSING,
    ).apply()
    assert missing.status == RequirementStatus.MISSING
    assert missing.evidence_items == []
    assert missing.evidence_quote is None
    assert missing.evidence_status == EvidenceStatus.NOT_APPLICABLE


def test_extracted_requirement_candidate_accepts_evidence_quotes_list() -> None:
    """Untrusted ExtractedRequirementCandidate accepts multi-quote arrays and null normalization."""
    multi = ExtractedRequirementCandidate(
        title="Payments",
        description="Support UPI and Razorpay.",
        proposed_status=RequirementStatus.CONFIRMED,
        evidence_quote="accept UPI",
        evidence_quotes=["integrate Razorpay"],
    )
    assert multi.evidence_quotes == ["integrate Razorpay"]

    null_quotes = ExtractedRequirementCandidate(
        title="Payments",
        description="Support UPI.",
        proposed_status=RequirementStatus.CONFIRMED,
        evidence_quote="accept UPI",
        evidence_quotes=None,  # type: ignore[arg-type]
    )
    assert null_quotes.evidence_quotes == []


def test_prioritized_decision_and_confirmed_exclusion_invariants() -> None:
    """PrioritizedDecision validates factor sums and excludes CONFIRMED items and RESOLVED conflicts."""
    from app.schemas import ConflictItem, ConflictRelationship, ConflictResolutionStatus

    factors = ImpactFactorScores(
        scope=2,
        budget_cost=3,
        timeline=2,
        architecture=1,
        operational_risk=2,
        total_score=10,
    )
    decision = PrioritizedDecision(
        decision_id="prio-req-gap-budget",
        rank=1,
        priority=ImpactLevel.HIGH,
        score=10,
        factor_scores=factors,
        title="Total project budget and pricing model",
        target_type="REQUIREMENT",
        target_status=RequirementStatus.MISSING,
        related_requirement_id="req-gap-budget",
        linked_question_id="q-budget",
        dimension_id="budget",
        reason="Missing project budget directly constrains architecture and scope.",
        risk_if_unresolved="Risk of proposing infeasible features beyond client budget.",
    )
    assert decision.priority == ImpactLevel.HIGH

    with pytest.raises(ValidationError, match="total_score"):
        ImpactFactorScores(
            scope=2,
            budget_cost=3,
            timeline=2,
            architecture=1,
            operational_risk=2,
            total_score=9,
        )

    with pytest.raises(ValidationError, match="Confirmed requirements"):
        PrioritizedDecision(
            decision_id="prio-bad-conf",
            rank=1,
            priority=ImpactLevel.HIGH,
            score=10,
            factor_scores=factors,
            title="Confirmed item",
            target_type="REQUIREMENT",
            target_status=RequirementStatus.CONFIRMED,
            related_requirement_id="req-c1",
            reason="Should fail.",
            risk_if_unresolved="Should fail.",
        )

    with pytest.raises(ValidationError, match="Resolved conflicts"):
        PrioritizedDecision(
            decision_id="prio-bad-res",
            rank=1,
            priority=ImpactLevel.LOW,
            score=3,
            factor_scores=ImpactFactorScores(
                scope=1, budget_cost=0, timeline=1, architecture=0, operational_risk=1, total_score=3
            ),
            title="Resolved conflict",
            target_type="CONFLICT",
            target_status=ConflictResolutionStatus.RESOLVED,
            related_conflict_id="conf-1",
            reason="Should fail.",
            risk_if_unresolved="Should fail.",
        )

    with pytest.raises(ValidationError, match="Confirmed requirements must not carry"):
        RequirementItem(
            id="req-c-prio",
            title="Confirmed feature",
            description="Verified catalog.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Product catalog",
            evidence_status=EvidenceStatus.VERIFIED,
            impact_level=ImpactLevel.HIGH,
        )

    confirmed = RequirementItem(
        id="req-c1",
        title="Booking page",
        description="Clinic booking page.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="booking page",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    unclear = RequirementItem(
        id="req-u1",
        title="Modern design",
        description="Clarify aesthetics.",
        status=RequirementStatus.UNCLEAR,
        evidence_quote="modern design",
        evidence_status=EvidenceStatus.VERIFIED,
        impact_level=ImpactLevel.LOW,
        impact_reason="Purely visual styling with low architectural impact.",
        risk_if_unresolved="Minor visual rework risk.",
    )
    question = ClarificationQuestion(
        id="q-u1",
        question="Do you have visual references?",
        target_item_id="req-u1",
        target_status=RequirementStatus.UNCLEAR,
        impact_level=ImpactLevel.LOW,
        impact_score=2,
    )
    brief = ProjectBrief(
        summary="Summary",
        confirmed_scope=["Booking page: Clinic booking page."],
        unresolved_decisions=["Modern design — [To be confirmed]: Clarify aesthetics."],
        deliverables=[],
        rendered_markdown="# Brief",
    )

    with pytest.raises(ValidationError, match="CONFIRMED requirement"):
        AnalysisResponse(
            original_request="Build a booking page with modern design.",
            requirements=[confirmed, unclear],
            clarification_questions=[question],
            prioritized_decisions=[
                PrioritizedDecision(
                    decision_id="prio-bad-ref",
                    rank=1,
                    priority=ImpactLevel.MEDIUM,
                    score=6,
                    factor_scores=ImpactFactorScores(
                        scope=1, budget_cost=1, timeline=1, architecture=2, operational_risk=1, total_score=6
                    ),
                    title="Sneaky confirmed ref",
                    target_type="REQUIREMENT",
                    target_status=RequirementStatus.UNCLEAR,
                    related_requirement_id="req-c1",
                    linked_question_id="q-u1",
                    reason="Bad ref.",
                    risk_if_unresolved="Bad ref.",
                )
            ],
            project_brief=brief,
            warnings=[],
        )

    # Conflict reference checks in AnalysisResponse
    resolved_conflict = ConflictItem(
        conflict_id="conf-res",
        title="Resolved shipping rule",
        involved_requirement_ids=["req-u1"],
        relationship=ConflictRelationship.CONTRADICTION,
        explanation="Already resolved.",
        evidence_items=[
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="booking page",
                start_offset=8,
                end_offset=20,
                verification_status=EvidenceStatus.VERIFIED,
            ),
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="modern design",
                start_offset=26,
                end_offset=39,
                verification_status=EvidenceStatus.VERIFIED,
            ),
        ],
        resolution_status=ConflictResolutionStatus.RESOLVED,
        linked_question_id=None,
    )
    with pytest.raises(ValidationError, match="RESOLVED conflict"):
        AnalysisResponse(
            original_request="Build a booking page with modern design.",
            requirements=[confirmed, unclear],
            clarification_questions=[question],
            conflicts=[resolved_conflict],
            prioritized_decisions=[
                PrioritizedDecision(
                    decision_id="prio-conf-res",
                    rank=1,
                    priority=ImpactLevel.HIGH,
                    score=9,
                    factor_scores=ImpactFactorScores(
                        scope=2, budget_cost=2, timeline=2, architecture=1, operational_risk=2, total_score=9
                    ),
                    title="Resolved conflict",
                    target_type="CONFLICT",
                    target_status=ConflictResolutionStatus.UNRESOLVED,
                    related_conflict_id="conf-res",
                    reason="Should reject resolved conflict.",
                    risk_if_unresolved="Should reject resolved conflict.",
                )
            ],
            project_brief=brief,
            warnings=[],
        )

    # Legacy Round 2 construction omitting M2 fields remains valid
    legacy_resp = AnalysisResponse(
        original_request="Build a booking page with modern design.",
        requirements=[confirmed, unclear],
        clarification_questions=[
            ClarificationQuestion(
                id="q-r2",
                question="Clarify style?",
                target_item_id="req-u1",
                target_status=RequirementStatus.UNCLEAR,
            )
        ],
        project_brief=brief,
        warnings=[],
    )
    assert legacy_resp.prioritized_decisions == []
    assert legacy_resp.latest_clarification_response is None
    assert legacy_resp.clarification_summary is None
    dumped = legacy_resp.model_dump()
    assert "change_history" not in dumped
    assert "conversation_history" not in dumped


def test_clarify_request_and_summary() -> None:
    """ClarifyRequest permits concise valid responses while blocking history bloat and mismatches."""
    original_request = "  Build an online shop with UPI and Cash on delivery.  "
    req_upi = RequirementItem(
        id="req-1",
        title="Online UPI Payments",
        description="Accept UPI.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="UPI",
        evidence_status=EvidenceStatus.VERIFIED,
        evidence_items=[
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="UPI",
                start_offset=31,
                end_offset=34,
                verification_status=EvidenceStatus.VERIFIED,
            )
        ],
        change_status=RequirementChangeStatus.UNCHANGED,
    )
    req_missing = RequirementItem(
        id="req-gap-budget",
        title="Total project budget",
        description="Clarify total budget.",
        status=RequirementStatus.MISSING,
    )
    brief = ProjectBrief(
        summary="Summary",
        confirmed_scope=["Online UPI Payments: Accept UPI."],
        unresolved_decisions=["Total project budget — [To be confirmed]: Clarify total budget."],
        deliverables=[
            DeliverableItem(
                id="del-1",
                title="Online UPI Payments",
                description="Accept UPI.",
                source_requirement_id="req-1",
            )
        ],
        rendered_markdown="# Brief",
    )
    prev_resp = AnalysisResponse(
        original_request=original_request,
        requirements=[req_upi, req_missing],
        clarification_questions=[
            ClarificationQuestion(
                id="q-budget",
                question="What is your target budget?",
                target_item_id="req-gap-budget",
                target_status=RequirementStatus.MISSING,
            )
        ],
        project_brief=brief,
    )

    for concise in ("No COD", "AWS", "Use UPI", "₹50,000", "  No  "):
        clarify_req = ClarifyRequest(
            original_request=original_request,
            latest_clarification_response=concise,
            previous_analysis=prev_resp,
        )
        assert clarify_req.latest_clarification_response == concise

    for invalid_reply in ("", "   ", "a", "?", "abc\x00def", "x" * 15001):
        with pytest.raises(ValidationError):
            ClarifyRequest(
                original_request=original_request,
                latest_clarification_response=invalid_reply,
                previous_analysis=prev_resp,
            )

    with pytest.raises(ValidationError, match="original_request must match"):
        ClarifyRequest(
            original_request="Build a completely different request.",
            latest_clarification_response="No COD",
            previous_analysis=prev_resp,
        )

    with pytest.raises(ValidationError):
        ClarifyRequest.model_validate(
            {
                "original_request": original_request,
                "latest_clarification_response": "No COD",
                "previous_analysis": prev_resp.model_dump(),
                "conversation_history": [{"role": "user", "text": "No COD"}],
            }
        )

    clarification_ev = EvidenceItem(
        source_id=EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE,
        quote="No COD",
        start_offset=0,
        end_offset=6,
        verification_status=EvidenceStatus.VERIFIED,
    )
    summary = ClarificationSummary(
        answered_count=1,
        partially_answered_count=0,
        unanswered_count=1,
        superseded_count=1,
        new_requirements=["AWS hosting"],
        changed_requirements=["Payment policy"],
        superseded_requirements=["Cash on delivery"],
        question_resolutions=[
            QuestionResolutionRecord(
                question_id="q-cod",
                previous_question="Keep COD?",
                target_item_id="req-cod",
                resolution_status=ClarificationResolutionStatus.SUPERSEDED,
                evidence_items=[clarification_ev],
                explanation="Client removed Cash on delivery.",
            )
        ],
        requirement_changes=[
            RequirementChangeRecord(
                requirement_id="req-cod",
                title="Cash on delivery",
                change_status=RequirementChangeStatus.SUPERSEDED,
                previous_status=RequirementStatus.CONFIRMED,
                current_status=RequirementStatus.CONFIRMED,
                summary="Explicitly excluded at latest stage.",
            )
        ],
        concise_summary="COD removed per client clarification; 1 open question remains.",
    )
    clarified_resp = AnalysisResponse(
        original_request=original_request,
        requirements=[req_upi, req_missing],
        clarification_questions=prev_resp.clarification_questions,
        project_brief=brief,
        latest_clarification_response="No COD",
        clarification_summary=summary,
    )
    assert clarified_resp.clarification_summary is not None
    assert clarified_resp.clarification_summary.superseded_count == 1
    assert "change_history" not in clarified_resp.model_dump()

    with pytest.raises(ValidationError, match="VERIFIED items"):
        QuestionResolutionRecord(
            question_id="q-1",
            previous_question="What budget?",
            target_item_id="req-gap-budget",
            resolution_status=ClarificationResolutionStatus.ANSWERED,
            evidence_items=[
                EvidenceItem(
                    source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                    quote="bad",
                    verification_status=EvidenceStatus.UNSUPPORTED,
                )
            ],
            explanation="Invalid evidence.",
        )


def test_reclassify_api_request_and_extracted_clarification_payload() -> None:
    """ReclassifyApiRequest, PREVIOUS_ACCEPTED_STAGE, and ExtractedClarificationPayload validate cleanly."""
    original_request = "Build an online shop with Stripe and PostgreSQL."
    prev_ev = EvidenceItem(
        source_id=EvidenceSourceId.PREVIOUS_ACCEPTED_STAGE,
        quote="Prefer PostgreSQL 16",
        start_offset=0,
        end_offset=20,
        verification_status=EvidenceStatus.VERIFIED,
    )
    item = RequirementItem(
        id="req-db",
        title="PostgreSQL database",
        description="Use PostgreSQL 16.",
        status=RequirementStatus.UNCLEAR,
        evidence_quote="Prefer PostgreSQL 16",
        evidence_status=EvidenceStatus.VERIFIED,
        evidence_items=[prev_ev],
        change_status=RequirementChangeStatus.CHANGED,
    )
    reclassified_conf = ReclassificationRequest(
        item=item,
        target_status=RequirementStatus.CONFIRMED,
    ).apply()
    assert reclassified_conf.change_status == RequirementChangeStatus.CHANGED
    reclassified_missing = ReclassificationRequest(
        item=item,
        target_status=RequirementStatus.MISSING,
    ).apply()
    assert reclassified_missing.change_status == RequirementChangeStatus.CHANGED

    analysis = AnalysisResponse(
        original_request=original_request,
        requirements=[item],
        project_brief=ProjectBrief(
            summary="Summary",
            confirmed_scope=[],
            unresolved_decisions=["PostgreSQL database — [To be confirmed]: Use PostgreSQL 16."],
            deliverables=[],
            rendered_markdown="# Brief",
        ),
    )
    api_req = ReclassifyApiRequest(
        original_request=original_request,
        current_analysis=analysis,
        requirement_id="req-db",
        target_status=RequirementStatus.CONFIRMED,
    )
    assert api_req.target_status == RequirementStatus.CONFIRMED

    with pytest.raises(ValidationError, match="current_analysis.original_request"):
        ReclassifyApiRequest(
            original_request="Different baseline text cleanly failing.",
            current_analysis=analysis,
            requirement_id="req-db",
            target_status=RequirementStatus.CONFIRMED,
        )

    with pytest.raises(ValidationError, match="requirement_id"):
        ReclassifyApiRequest(
            original_request=original_request,
            current_analysis=analysis,
            requirement_id="   ",
            target_status=RequirementStatus.CONFIRMED,
        )

    extracted = ExtractedClarificationPayload.model_validate(
        {
            "requirements": [
                {
                    "id": "req-pay",
                    "title": "Online payments only",
                    "description": "Drop cash on delivery.",
                    "proposed_status": "CONFIRMED",
                    "evidence_quote": "online only",
                    "evidence_passages": [{"quote": "online only"}],
                    "proposed_change_status": "CHANGED",
                    "replaces_requirement_id": "req-cod",
                    "ignored_ai_extra": "stripped",
                }
            ],
            "question_updates": None,
            "conflicts": None,
            "unexpected_top_level": "ignored",
        }
    )
    assert extracted.question_updates == []
    assert extracted.conflicts == []
    assert extracted.requirements[0].source_id == EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value
    assert extracted.requirements[0].evidence_passages[0].source_id == (
        EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value
    )


def test_max_clarify_body_bytes_settings_and_route_limits() -> None:
    """Clarification routes use max_clarify_body_bytes while /api/analyze keeps max_body_bytes."""
    settings = Settings(_env_file=None)
    assert settings.max_body_bytes == 65536
    assert settings.max_clarify_body_bytes == 524288

    custom = Settings(_env_file=None, max_body_bytes=1024, max_clarify_body_bytes=262144)
    assert get_max_body_bytes_for_path("/api/analyze", custom) == 1024
    assert get_max_body_bytes_for_path("/api/clarify", custom) == 262144
    assert get_max_body_bytes_for_path("/api/clarify/", custom) == 262144
    assert get_max_body_bytes_for_path("/api/reclassify", custom) == 262144


def test_decision_owner_and_subfacet_fields_preserve_backward_compatibility() -> None:
    """New Wave 1 ownership and subfacet fields remain optional without assigning CLIENT to legacy items."""
    legacy_tech = RequirementItem(
        id="req-db-legacy",
        title="Database Selection",
        description="No database technology specified.",
        status=RequirementStatus.MISSING,
    )
    assert legacy_tech.decision_owner is None
    assert legacy_tech.parent_requirement_id is None
    assert legacy_tech.subfacet_key is None

    subfacet = RequirementItem(
        id="req-brand",
        title="Chocolate brand identity and guidelines",
        description="Clarify chocolate brand visual identity.",
        status=RequirementStatus.UNCLEAR,
        evidence_quote="reflects our chocolate brand",
        evidence_status=EvidenceStatus.VERIFIED,
        evidence_items=[
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="reflects our chocolate brand",
                start_offset=0,
                end_offset=28,
                verification_status=EvidenceStatus.VERIFIED,
            )
        ],
        decision_owner=DecisionOwner.CLIENT,
        parent_requirement_id="req-design",
        subfacet_key="brand_guidelines",
    )
    reclassified = ReclassificationRequest(
        item=subfacet,
        target_status=RequirementStatus.CONFIRMED,
    ).apply()
    assert reclassified.decision_owner == DecisionOwner.CLIENT
    assert reclassified.parent_requirement_id == "req-design"
    assert reclassified.subfacet_key == "brand_guidelines"

    reclassified_missing = ReclassificationRequest(
        item=subfacet,
        target_status=RequirementStatus.MISSING,
    ).apply()
    assert reclassified_missing.decision_owner == DecisionOwner.CLIENT
    assert reclassified_missing.parent_requirement_id == "req-design"
    assert reclassified_missing.subfacet_key == "brand_guidelines"

    with pytest.raises(ValidationError, match="parent_requirement_id"):
        RequirementItem(
            id="req-bad-parent",
            title="Invalid parent",
            description="Blank parent ID rejected.",
            status=RequirementStatus.MISSING,
            parent_requirement_id="   ",
        )

    decision = PrioritizedDecision(
        decision_id="prio-dev",
        rank=1,
        priority=ImpactLevel.LOW,
        score=3,
        factor_scores=ImpactFactorScores(
            scope=1, budget_cost=0, timeline=0, architecture=2, operational_risk=0, total_score=3
        ),
        title="Database technology",
        target_type="REQUIREMENT",
        target_status=RequirementStatus.MISSING,
        related_requirement_id="req-db-legacy",
        reason="Engineering choice.",
        risk_if_unresolved="Decided during technical setup.",
        decision_owner=DecisionOwner.DEVELOPER,
    )
    assert decision.decision_owner == DecisionOwner.DEVELOPER

    legacy_decision = PrioritizedDecision(
        decision_id="prio-legacy",
        rank=2,
        priority=ImpactLevel.LOW,
        score=3,
        factor_scores=ImpactFactorScores(
            scope=1, budget_cost=0, timeline=0, architecture=2, operational_risk=0, total_score=3
        ),
        title="Legacy item",
        target_type="REQUIREMENT",
        target_status=RequirementStatus.MISSING,
        related_requirement_id="req-db-legacy",
        reason="Legacy reason.",
        risk_if_unresolved="Legacy risk.",
    )
    assert legacy_decision.decision_owner is None
