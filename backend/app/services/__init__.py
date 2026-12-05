"""Domain and external integration services for BriefReady."""

from app.services.analyzer import RequestLimitValidationError, analyze_client_request
from app.services.brief_builder import (
    build_analysis_response,
    build_clarification_questions,
    build_deliverables,
    build_project_brief,
    is_deliverable_eligible,
)
from app.services.completeness import (
    COMPLETENESS_DIMENSIONS,
    CompletenessDimension,
    CompletenessOutcome,
    evaluate_completeness,
)
from app.services.evidence_verifier import (
    QuoteVerificationResult,
    VerificationOutcome,
    verify_quote,
    verify_reclassification,
    verify_requirements,
)
from app.services.gemini_client import (
    GeminiIntegrationError,
    GeminiRequirementExtractor,
)

__all__ = [
    "COMPLETENESS_DIMENSIONS",
    "CompletenessDimension",
    "CompletenessOutcome",
    "GeminiIntegrationError",
    "GeminiRequirementExtractor",
    "QuoteVerificationResult",
    "RequestLimitValidationError",
    "VerificationOutcome",
    "analyze_client_request",
    "build_analysis_response",
    "build_clarification_questions",
    "build_deliverables",
    "build_project_brief",
    "evaluate_completeness",
    "is_deliverable_eligible",
    "verify_quote",
    "verify_reclassification",
    "verify_requirements",
]
