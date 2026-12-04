"""Tests for Round 2 Pydantic schemas and evidence invariants."""

from pydantic import ValidationError
import pytest

from app.schemas import (
    AnalysisRequest,
    AnalysisResponse,
    ClarificationQuestion,
    DeliverableItem,
    EvidenceStatus,
    ProjectBrief,
    ReclassificationRequest,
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


def test_clarification_question_must_reference_unclear_or_missing_and_has_no_impact_scoring() -> None:
    """Clarification questions reject CONFIRMED targets and exclude Round 3 impact fields."""
    question = ClarificationQuestion(
        id="q-1",
        question="What appointment slot durations should the booking form support?",
        target_item_id="req-u1",
        target_status=RequirementStatus.UNCLEAR,
    )
    assert question.target_item_id == "req-u1"
    assert "impact_level" not in ClarificationQuestion.model_fields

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
