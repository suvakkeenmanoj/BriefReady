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
