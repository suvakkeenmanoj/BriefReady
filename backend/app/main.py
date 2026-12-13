"""FastAPI application entrypoint and security middleware configuration."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api import api_router
from app.core.config import Settings, get_settings
from app.schemas.brief import ErrorResponse
from app.services.analyzer import RequestLimitValidationError
from app.services.gemini_client import GeminiIntegrationError

logger = logging.getLogger(__name__)

_CLARIFY_BODY_LIMIT_PATHS = frozenset({"/api/clarify", "/api/reclassify"})


def get_max_body_bytes_for_path(path: str, settings: Settings) -> int:
    """Return the configured request size cap for an API route path."""
    normalized_path = path.rstrip("/") or "/"
    if normalized_path in _CLARIFY_BODY_LIMIT_PATHS:
        return settings.max_clarify_body_bytes
    return settings.max_body_bytes


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Manage application startup and shutdown lifecycle."""
    yield


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    resolved_settings = settings or get_settings()

    app = FastAPI(
        title=resolved_settings.app_name,
        debug=resolved_settings.debug,
        lifespan=lifespan,
    )

    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=resolved_settings.allowed_hosts,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type"],
    )

    @app.middleware("http")
    async def enforce_max_body_size(request: Request, call_next):
        max_bytes = get_max_body_bytes_for_path(request.url.path, resolved_settings)
        content_length = request.headers.get("content-length")
        if content_length is not None:
            try:
                if int(content_length) > max_bytes:
                    error = ErrorResponse(
                        error_code="payload_too_large",
                        message=f"Request body exceeds maximum allowed size of {max_bytes} bytes.",
                    )
                    return JSONResponse(
                        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                        content=error.model_dump(),
                    )
            except ValueError:
                error = ErrorResponse(
                    error_code="invalid_content_length",
                    message="Invalid Content-Length header.",
                )
                return JSONResponse(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    content=error.model_dump(),
                )

        if request.method in {"POST", "PUT", "PATCH"}:
            body = await request.body()
            if len(body) > max_bytes:
                error = ErrorResponse(
                    error_code="payload_too_large",
                    message=f"Request body exceeds maximum allowed size of {max_bytes} bytes.",
                )
                return JSONResponse(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    content=error.model_dump(),
                )

        return await call_next(request)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        details = [
            f"{'.'.join(str(part) for part in err.get('loc', ()))}: {err.get('msg', 'Invalid value')}"
            for err in exc.errors()
        ]
        payload = ErrorResponse(
            error_code="validation_error",
            message="Request validation failed.",
            details=details,
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=payload.model_dump(),
        )

    @app.exception_handler(RequestLimitValidationError)
    async def handle_limit_validation_error(
        _: Request, exc: RequestLimitValidationError
    ) -> JSONResponse:
        payload = ErrorResponse(
            error_code="validation_error",
            message="Request validation failed.",
            details=[exc.message],
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=payload.model_dump(),
        )

    @app.exception_handler(GeminiIntegrationError)
    async def handle_gemini_error(_: Request, exc: GeminiIntegrationError) -> JSONResponse:
        payload = ErrorResponse(
            error_code=exc.error_code,
            message=exc.message,
        )
        return JSONResponse(status_code=exc.status_code, content=payload.model_dump())

    @app.exception_handler(HTTPException)
    async def handle_http_exception(_: Request, exc: HTTPException) -> JSONResponse:
        payload = ErrorResponse(
            error_code="http_error",
            message=str(exc.detail) if exc.detail else "Request could not be processed.",
        )
        return JSONResponse(status_code=exc.status_code, content=payload.model_dump())

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_: Request, __: Exception) -> JSONResponse:
        logger.exception("Unhandled server exception occurred.")
        payload = ErrorResponse(
            error_code="internal_error",
            message="An unexpected server error occurred.",
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=payload.model_dump(),
        )

    app.include_router(api_router)
    return app


app = create_app()
