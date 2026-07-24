from collections.abc import AsyncIterator
from datetime import UTC, datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient

from forgeserve.api import api_router, register_exception_handlers
from forgeserve.api.dependencies import ApiContainer
from forgeserve.auth.principal import Principal
from forgeserve.middleware.request_context import RequestContextMiddleware
from forgeserve.schemas.chat import (
    ChatCompletionResponse,
    StreamEvent,
    TokenUsage,
)


class FakeAuthentication:
    async def authenticate_api_key(self, raw_api_key: str) -> Principal:
        return Principal("usr_test", "key_test", frozenset({"chat:write", "models:write"}))


class AllowAllLimiter:
    async def check(self, *, principal: Principal, operation: str) -> None:
        return None


class FakeChat:
    async def complete(self, *, payload, principal, request_id) -> ChatCompletionResponse:
        return ChatCompletionResponse(
            request_id=request_id,
            model="mock",
            content="hello",
            usage=TokenUsage(prompt_tokens=1, completion_tokens=1, total_tokens=2),
            finish_reason="stop",
            created_at=datetime.now(UTC),
        )

    def stream(self, *, payload, principal, request_id) -> AsyncIterator[StreamEvent]:
        async def events() -> AsyncIterator[StreamEvent]:
            yield StreamEvent(
                event="token",
                data={"request_id": request_id, "token": "hello"},
            )
            yield StreamEvent(
                event="completed",
                data={"request_id": request_id, "finish_reason": "stop"},
            )

        return events()

    async def cancel(self, *, request_id, principal) -> bool:
        return True


def build_test_client() -> TestClient:
    app = FastAPI()
    app.add_middleware(RequestContextMiddleware)
    app.include_router(api_router)
    register_exception_handlers(app)
    app.state.api_container = ApiContainer(
        authentication=FakeAuthentication(),
        rate_limiter=AllowAllLimiter(),
        chat=FakeChat(),
        conversations=object(),
        feedback=object(),
        health=object(),
        models=object(),
    )
    return TestClient(app)


def test_non_streaming_completion_returns_request_id() -> None:
    with build_test_client() as client:
        response = client.post(
            "/v1/chat/completions",
            headers={"Authorization": "Bearer fs_live_test_key_long_enough"},
            json={
                "stream": False,
                "messages": [{"role": "user", "content": "hello"}],
            },
        )
    assert response.status_code == 200
    assert response.json()["content"] == "hello"
    assert response.headers["x-request-id"].startswith("req_")


def test_streaming_completion_uses_sse() -> None:
    with build_test_client() as client:
        response = client.post(
            "/v1/chat/completions",
            headers={"Authorization": "Bearer fs_live_test_key_long_enough"},
            json={
                "stream": True,
                "messages": [{"role": "user", "content": "hello"}],
            },
        )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "event: token" in response.text
    assert '"token":"hello"' in response.text
