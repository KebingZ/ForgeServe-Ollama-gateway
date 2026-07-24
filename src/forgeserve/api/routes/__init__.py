"""Compose all version-one route modules into one router."""

from fastapi import APIRouter

from forgeserve.api.routes import chat, conversations, feedback, health, metrics, models

api_router = APIRouter()

# Health endpoints intentionally live outside /v1 so infrastructure probes do
# not depend on an API version.
api_router.include_router(health.router)
api_router.include_router(metrics.router)

v1_router = APIRouter(prefix="/v1")
v1_router.include_router(chat.router)
v1_router.include_router(conversations.router)
v1_router.include_router(feedback.router)
v1_router.include_router(models.router)

api_router.include_router(v1_router)

__all__ = ["api_router"]
