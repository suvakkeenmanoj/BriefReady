"""Clarification reconciliation and human reclassification routes."""

from fastapi import APIRouter, Depends

from app.api.analyze import get_gemini_extractor
from app.core.config import Settings, get_settings
from app.schemas.brief import (
    AnalysisResponse,
    ClarifyRequest,
    ErrorResponse,
    ReclassifyApiRequest,
)
from app.services.clarification_reconciler import (
    clarify_project_state,
    reclassify_project_requirement,
)
from app.services.gemini_client import GeminiRequirementExtractor

router = APIRouter(prefix="/api", tags=["clarification"])


@router.post(
    "/clarify",
    response_model=AnalysisResponse,
    responses={
        400: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        502: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
        504: {"model": ErrorResponse},
    },
)
async def clarify_request(
    payload: ClarifyRequest,
    settings: Settings = Depends(get_settings),
    extractor: GeminiRequirementExtractor = Depends(get_gemini_extractor),
) -> AnalysisResponse:
    """Reconcile the latest client clarification response with baseline request and prior snapshot."""
    return await clarify_project_state(
        payload=payload,
        settings=settings,
        extractor=extractor,
    )


@router.post(
    "/reclassify",
    response_model=AnalysisResponse,
    responses={
        400: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def reclassify_request(payload: ReclassifyApiRequest) -> AnalysisResponse:
    """Apply deterministic requirement reclassification and resynchronize workspace outputs."""
    return reclassify_project_requirement(payload)
