"""ForgeServe composition root and ASGI application."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis

from forgeserve.api import api_router, register_exception_handlers
from forgeserve.api.dependencies import ApiContainer
from forgeserve.auth.repository import ApiKeyRepository
from forgeserve.auth.service import APIKeyAuthenticationService
from forgeserve.config import Settings, get_settings
from forgeserve.conversations.repository import ConversationRepository
from forgeserve.conversations.service import ConversationService
from forgeserve.database.session import Database, create_database
from forgeserve.feedback.repository import FeedbackRepository
from forgeserve.feedback.service import FeedbackService
from forgeserve.inference.chat_service import ChatService
from forgeserve.inference.client import InferenceClient, VLLMInferenceClient
from forgeserve.inference.mock_client import MockInferenceClient
from forgeserve.inference.model_registry import ModelRegistry, ModelRuntime
from forgeserve.inference.ollama_client import OllamaInferenceClient
from forgeserve.inference.repository import InferenceRepository
from forgeserve.inference.scheduler import InferenceScheduler
from forgeserve.middleware.request_context import RequestContextMiddleware
from forgeserve.observability.health import HealthService
from forgeserve.observability.logging import configure_logging
from forgeserve.observability.metrics import InferenceMetrics, MetricsMiddleware
from forgeserve.observability.tracing import configure_tracing
from forgeserve.rate_limit.redis_limiter import RedisRateLimiter


def build_model_registry(settings: Settings) -> ModelRegistry:
    runtimes: list[ModelRuntime] = []
    for endpoint in settings.model_endpoints:
        client: InferenceClient
        if endpoint.backend == "mock":
            client = MockInferenceClient()
        elif endpoint.backend == "vllm":
            client = VLLMInferenceClient(
                endpoint.base_url,
                api_key=endpoint.api_key.get_secret_value() if endpoint.api_key else None,
                timeout_seconds=endpoint.timeout_seconds,
            )
        else:
            client = OllamaInferenceClient(
                endpoint.base_url,
                model_id=endpoint.id,
                timeout_seconds=endpoint.timeout_seconds,
                keep_alive=endpoint.keep_alive,
                think=endpoint.think,
            )
        runtimes.append(ModelRuntime(id=endpoint.id, backend=endpoint.backend, client=client))
    return ModelRegistry(runtimes, active_model_id=settings.active_model_id)


def build_container(
    settings: Settings,
    *,
    database: Database,
    redis: Redis,
    registry: ModelRegistry,
) -> ApiContainer:
    api_keys = ApiKeyRepository(database.session_factory)
    conversation_repository = ConversationRepository(database.session_factory)
    inference_repository = InferenceRepository(database.session_factory)
    feedback_repository = FeedbackRepository(database.session_factory)
    scheduler = InferenceScheduler(
        max_concurrency=settings.inference_max_concurrency,
        max_queue_size=settings.inference_max_queue_size,
        queue_timeout_seconds=settings.inference_queue_timeout_seconds,
    )
    return ApiContainer(
        authentication=APIKeyAuthenticationService(api_keys),
        rate_limiter=RedisRateLimiter(
            redis,
            default_limit_per_minute=settings.default_rate_limit_per_minute,
            fail_open=settings.rate_limit_fail_open,
        ),
        chat=ChatService(
            registry=registry,
            scheduler=scheduler,
            repository=inference_repository,
            conversations=conversation_repository,
            metrics=InferenceMetrics(),
            timeout_seconds=settings.inference_timeout_seconds,
        ),
        conversations=ConversationService(conversation_repository),
        feedback=FeedbackService(feedback_repository),
        health=HealthService(
            session_factory=database.session_factory,
            redis=redis,
            registry=registry,
        ),
        models=registry,
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(
        level=settings.log_level,
        json_logs=settings.app_env == "production",
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        database = create_database(settings.database_url, echo=settings.debug)
        redis = Redis.from_url(settings.redis_url, decode_responses=True)
        registry = build_model_registry(settings)
        if settings.auto_create_tables:
            await database.create_tables()
        app.state.api_container = build_container(
            settings,
            database=database,
            redis=redis,
            registry=registry,
        )
        yield
        await registry.close()
        await redis.aclose()
        await database.close()

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="Production-oriented gateway for self-hosted language models.",
        lifespan=lifespan,
        debug=settings.debug,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID", "Retry-After"],
    )
    app.add_middleware(MetricsMiddleware)
    app.add_middleware(RequestContextMiddleware)
    app.include_router(api_router)
    register_exception_handlers(app)
    configure_tracing(
        app,
        enabled=settings.otel_enabled,
        service_name="forgeserve-api",
        endpoint=settings.otel_exporter_otlp_endpoint,
    )
    return app


app = create_app()
