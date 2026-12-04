"""Health check route."""

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.schemas.brief import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def read_health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Return service health metadata without exposing credentials."""
    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        environment=settings.app_env,
    )
