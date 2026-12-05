"""Analysis route handler for client request processing."""

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.schemas.brief import AnalysisRequest, AnalysisResponse, ErrorResponse
from app.services.analyzer import analyze_client_request
from app.services.gemini_client import GeminiRequirementExtractor

router = APIRouter(prefix="/api", tags=["analysis"])


def get_gemini_extractor(
    settings: Settings = Depends(get_settings),
) -> GeminiRequirementExtractor:
    """Provide a GeminiRequirementExtractor dependency bound to runtime settings."""
    return GeminiRequirementExtractor(settings)


@router.post(
    "/analyze",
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
async def analyze_request(
    payload: AnalysisRequest,
    settings: Settings = Depends(get_settings),
    extractor: GeminiRequirementExtractor = Depends(get_gemini_extractor),
) -> AnalysisResponse:
    """Extract, verify, and assemble a project brief from an informal client request."""
    return await analyze_client_request(
        request_payload=payload,
        settings=settings,
        extractor=extractor,
    )
