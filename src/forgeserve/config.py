"""Environment-backed application configuration."""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class ModelEndpoint(BaseModel):
    """One model version and the server that owns it."""

    id: str
    backend: Literal["mock", "vllm", "ollama"] = "mock"
    base_url: str = "http://localhost:8001"
    api_key: SecretStr | None = None
    timeout_seconds: float = Field(default=60.0, gt=0, le=600)
    keep_alive: str = "10m"
    think: bool = False


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "ForgeServe"
    app_env: Literal["development", "test", "production"] = "development"
    debug: bool = False
    host: str = "0.0.0.0"
    port: int = Field(default=8000, ge=1, le=65535)
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:3000,http://localhost:8080"

    database_url: str = "postgresql+asyncpg://forgeserve:forgeserve@localhost:5432/forgeserve"
    redis_url: str = "redis://localhost:6379/0"
    auto_create_tables: bool = False

    default_rate_limit_per_minute: int = Field(default=30, ge=1)
    rate_limit_fail_open: bool = False
    inference_max_concurrency: int = Field(default=2, ge=1, le=128)
    inference_max_queue_size: int = Field(default=20, ge=0, le=10000)
    inference_queue_timeout_seconds: float = Field(default=10.0, gt=0)
    inference_timeout_seconds: float = Field(default=60.0, gt=0)

    active_model_id: str = "mock-1.5b-v1"
    model_endpoints_json: str = (
        '[{"id":"mock-1.5b-v1","backend":"mock","base_url":"http://localhost:8001"}]'
    )

    otel_enabled: bool = False
    otel_exporter_otlp_endpoint: str | None = None

    @field_validator("log_level")
    @classmethod
    def normalise_log_level(cls, value: str) -> str:
        return value.upper()

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def model_endpoints(self) -> list[ModelEndpoint]:
        raw = json.loads(self.model_endpoints_json)
        endpoints = [ModelEndpoint.model_validate(item) for item in raw]
        if not endpoints:
            raise ValueError("MODEL_ENDPOINTS_JSON must contain at least one model")
        ids = [endpoint.id for endpoint in endpoints]
        if len(ids) != len(set(ids)):
            raise ValueError("MODEL_ENDPOINTS_JSON contains duplicate model IDs")
        if self.active_model_id not in ids:
            raise ValueError("ACTIVE_MODEL_ID must reference a configured model")
        return endpoints


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
