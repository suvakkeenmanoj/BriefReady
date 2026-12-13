"""Domain and external integration services for BriefReady."""

from app.services.analyzer import RequestLimitValidationError, analyze_client_request
from app.services.brief_builder import (
    build_analysis_response,
    build_clarification_questions,
    build_deliverables,
    build_project_brief,
    is_deliverable_eligible,
    reconcile_conflict_questions,
)
from app.services.clarification_reconciler import (
    clarify_project_state,
    reclassify_project_requirement,
)
from app.services.completeness import (
    COMPLETENESS_DIMENSIONS,
    CompletenessDimension,
    CompletenessOutcome,
    DimensionAssessment,
    ProjectContextProfile,
    build_project_context_profile,
    evaluate_completeness,
)
from app.services.conflict_analyzer import ConflictAnalysisOutcome, analyze_conflicts
from app.services.evidence_verifier import (
    QuoteVerificationResult,
    VerificationOutcome,
    find_all_quote_matches,
    verify_candidate_evidence_across_sources,
    verify_quote,
    verify_quote_in_sources,
    verify_reclassification,
    verify_requirements,
)
from app.services.prioritizer import PrioritizationOutcome, prioritize_decisions
from app.services.gemini_client import (
    GeminiExecutionInfo,
    GeminiIntegrationError,
    GeminiRequirementExtractor,
    ModelCooldownRegistry,
    get_default_model_cooldown_registry,
    reset_default_model_cooldowns,
)

__all__ = [
    "COMPLETENESS_DIMENSIONS",
    "CompletenessDimension",
    "CompletenessOutcome",
    "ConflictAnalysisOutcome",
    "DimensionAssessment",
    "ProjectContextProfile",
    "GeminiExecutionInfo",
    "GeminiIntegrationError",
    "GeminiRequirementExtractor",
    "ModelCooldownRegistry",
    "PrioritizationOutcome",
    "QuoteVerificationResult",
    "RequestLimitValidationError",
    "VerificationOutcome",
    "analyze_client_request",
    "analyze_conflicts",
    "build_analysis_response",
    "build_clarification_questions",
    "build_deliverables",
    "build_project_brief",
    "build_project_context_profile",
    "clarify_project_state",
    "evaluate_completeness",
    "find_all_quote_matches",
    "get_default_model_cooldown_registry",
    "is_deliverable_eligible",
    "prioritize_decisions",
    "reclassify_project_requirement",
    "reconcile_conflict_questions",
    "reset_default_model_cooldowns",
    "verify_candidate_evidence_across_sources",
    "verify_quote",
    "verify_quote_in_sources",
    "verify_reclassification",
    "verify_requirements",
]
