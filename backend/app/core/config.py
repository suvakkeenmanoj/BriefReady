"""Application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


def _parse_csv_list(value: str | list[str]) -> list[str]:
    """Parse a comma-separated string or list into trimmed non-empty entries."""
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return [item.strip() for item in value if item.strip()]


class Settings(BaseSettings):
    """Typed runtime configuration for the BriefReady API."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "BriefReady API"
    app_env: str = "development"
    debug: bool = False

    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )
    allowed_hosts: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["localhost", "127.0.0.1", "testserver"]
    )

    min_request_chars: int = Field(default=10, ge=1)
    max_request_chars: int = Field(default=15000, ge=100, le=100000)
    max_body_bytes: int = Field(default=65536, ge=1024, le=1048576)
    max_clarify_body_bytes: int = Field(default=524288, ge=1024, le=2097152)

    gemini_api_key: SecretStr | None = None
    gemini_model: str = ""
    gemini_models: Annotated[list[str], NoDecode] = Field(default_factory=list)
    gemini_model_cooldown_seconds: float = Field(default=60.0, ge=1.0, le=86400.0)
    gemini_timeout_seconds: float = Field(default=45.0, gt=0.0, le=120.0)

    @field_validator("cors_origins", mode="before")
    @classmethod
    def validate_cors_origins(cls, value: str | list[str]) -> list[str]:
        origins = _parse_csv_list(value)
        if "*" in origins:
            raise ValueError("Wildcard '*' is not allowed in cors_origins")
        return origins

    @field_validator("allowed_hosts", mode="before")
    @classmethod
    def validate_allowed_hosts(cls, value: str | list[str]) -> list[str]:
        hosts = _parse_csv_list(value)
        return hosts or ["localhost", "127.0.0.1"]

    @field_validator("gemini_model", mode="before")
    @classmethod
    def normalize_gemini_model(cls, value: str | None) -> str:
        if value is None:
            return ""
        return value.strip()

    @field_validator("gemini_models", mode="before")
    @classmethod
    def validate_gemini_models(cls, value: str | list[str] | None) -> list[str]:
        if value is None:
            return []
        return list(dict.fromkeys(_parse_csv_list(value)))

    def resolved_gemini_models(self) -> list[str]:
        """Return configured Gemini models in fallback order (GEMINI_MODELS over GEMINI_MODEL)."""
        if self.gemini_models:
            return list(self.gemini_models)
        if self.gemini_model:
            return [self.gemini_model]
        return []


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
