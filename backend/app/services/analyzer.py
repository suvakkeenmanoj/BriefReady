"""Orchestration service for Round 2 client request analysis."""

from app.core.config import Settings
from app.schemas.brief import AnalysisRequest, AnalysisResponse
from app.services.brief_builder import build_analysis_response
from app.services.gemini_client import GeminiRequirementExtractor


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
    """Validate input, extract candidates via Gemini, verify deterministically, and build brief."""
    verbatim_request = request_payload.client_request
    _validate_configured_length(verbatim_request, settings)

    active_extractor = extractor or GeminiRequirementExtractor(settings)
    extracted_payload = await active_extractor.extract(verbatim_request)

    return build_analysis_response(
        original_request=verbatim_request,
        payload=extracted_payload,
    )
