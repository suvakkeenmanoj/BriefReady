"""Orchestration service for Round 2 client request analysis."""

import logging
import time
from uuid import uuid4

from app.core.config import Settings
from app.schemas.brief import AnalysisRequest, AnalysisResponse, EvidenceSourceId
from app.services.brief_builder import (
    build_clarification_questions,
    build_project_brief,
    reconcile_conflict_questions,
)
from app.services.completeness import evaluate_completeness
from app.services.conflict_analyzer import analyze_conflicts
from app.services.evidence_verifier import verify_requirements
from app.services.gemini_client import GeminiRequirementExtractor
from app.services.prioritizer import prioritize_decisions

logger = logging.getLogger(__name__)


class RequestLimitValidationError(Exception):
    """Raised when a request violates configured runtime character limits."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def _validate_configured_length(client_request: str, settings: Settings) -> None:
    """Enforce configurable Settings length bounds consistently."""
    stripped = client_request.strip()
    if len(stripped) < settings.min_request_chars:
        raise RequestLimitValidationError(
            f"client_request must contain at least {settings.min_request_chars} "
            "non-whitespace characters."
        )

    if len(client_request) > settings.max_request_chars:
        raise RequestLimitValidationError(
            f"client_request exceeds configured maximum length of "
            f"{settings.max_request_chars} characters."
        )


async def analyze_client_request(
    request_payload: AnalysisRequest,
    settings: Settings,
    extractor: GeminiRequirementExtractor | None = None,
) -> AnalysisResponse:
    """Validate input, extract candidates via Gemini, verify deterministically, check completeness, and build brief."""
    verbatim_request = request_payload.client_request
    _validate_configured_length(verbatim_request, settings)

    request_id = uuid4().hex[:12]
    started_at = time.perf_counter()
    logger.info("stage=analysis_start request_id=%s", request_id)

    active_extractor = extractor or GeminiRequirementExtractor(settings)
    extracted_payload = await active_extractor.extract(
        verbatim_request,
        request_id=request_id,
    )

    verification = verify_requirements(verbatim_request, extracted_payload.requirements)
    conflict_outcome = analyze_conflicts(
        {EvidenceSourceId.ORIGINAL_REQUEST.value: verbatim_request},
        verification.requirements,
        extracted_payload.conflicts,
        id_mapping=verification.id_mapping,
        category_by_id=verification.category_by_id,
    )
    completeness = evaluate_completeness(
        original_request=verbatim_request,
        verified_requirements=conflict_outcome.requirements,
        category_by_id=verification.category_by_id,
    )
    questions, question_warnings = build_clarification_questions(
        requirements=completeness.requirements,
        candidates=extracted_payload.clarification_questions,
        id_mapping=verification.id_mapping,
        suggested_questions=completeness.suggested_questions,
        category_by_id=verification.category_by_id,
        conflicts=conflict_outcome.conflicts,
        conflict_target_by_id=conflict_outcome.conflict_target_by_id,
        conflict_questions=conflict_outcome.suggested_questions,
        original_request=verbatim_request,
    )
    linked_conflicts = reconcile_conflict_questions(conflict_outcome.conflicts, questions)
    prioritization = prioritize_decisions(
        verbatim_request,
        completeness.requirements,
        questions,
        linked_conflicts,
        context_profile=completeness.context_profile,
        dimension_reasons=completeness.dimension_reasons,
        category_by_id=verification.category_by_id,
    )
    brief = build_project_brief(
        prioritization.requirements,
        category_by_id=verification.category_by_id,
        clarification_questions=prioritization.clarification_questions,
    )

    elapsed_ms = max(0, round((time.perf_counter() - started_at) * 1000))
    execution_info = getattr(active_extractor, "last_extraction_info", None)
    selected_model = getattr(execution_info, "selected_model", None) or "unknown"
    fallback_used = bool(getattr(execution_info, "fallback_used", False))
    logger.info(
        "stage=analysis_complete request_id=%s elapsed_ms=%d model=%s fallback_used=%s "
        "requirements=%d conflicts=%d prioritized=%d questions=%d deliverables=%d",
        request_id,
        elapsed_ms,
        selected_model,
        fallback_used,
        len(prioritization.requirements),
        len(prioritization.conflicts),
        len(prioritization.prioritized_decisions),
        len(prioritization.clarification_questions),
        len(brief.deliverables),
    )

    return AnalysisResponse(
        original_request=verbatim_request,
        requirements=prioritization.requirements,
        clarification_questions=prioritization.clarification_questions,
        conflicts=prioritization.conflicts,
        prioritized_decisions=prioritization.prioritized_decisions,
        project_brief=brief,
        warnings=[*verification.warnings, *conflict_outcome.warnings, *question_warnings],
    )
