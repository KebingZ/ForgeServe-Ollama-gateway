from __future__ import annotations

import json
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol

import httpx

from forgeserve.inference.errors import ModelClientError, ModelProtocolError, ModelTimeoutError
from forgeserve.schemas.chat import ChatMessage


@dataclass(frozen=True, slots=True)
class GenerationConfig:
    max_tokens: int
    temperature: float
    top_p: float
    stop: list[str]


@dataclass(frozen=True, slots=True)
class GenerationResult:
    content: str
    prompt_tokens: int
    completion_tokens: int
    finish_reason: str


class InferenceClient(Protocol):
    async def complete(
        self, *, model: str, messages: list[ChatMessage], config: GenerationConfig
    ) -> GenerationResult: ...

    def stream(
        self, *, model: str, messages: list[ChatMessage], config: GenerationConfig
    ) -> AsyncIterator[str]: ...

    async def health(self) -> bool: ...

    async def close(self) -> None: ...


class VLLMInferenceClient:
    """OpenAI-compatible HTTP client for a self-hosted vLLM server."""

    def __init__(
        self,
        base_url: str,
        *,
        api_key: str | None = None,
        timeout_seconds: float = 60.0,
    ) -> None:
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers=headers,
            timeout=httpx.Timeout(timeout_seconds, connect=10.0),
        )

    @staticmethod
    def _payload(
        model: str,
        messages: list[ChatMessage],
        config: GenerationConfig,
        *,
        stream: bool,
    ) -> dict[str, object]:
        return {
            "model": model,
            "messages": [message.model_dump() for message in messages],
            "max_tokens": config.max_tokens,
            "temperature": config.temperature,
            "top_p": config.top_p,
            "stop": config.stop or None,
            "stream": stream,
        }

    async def complete(
        self, *, model: str, messages: list[ChatMessage], config: GenerationConfig
    ) -> GenerationResult:
        try:
            response = await self._client.post(
                "/v1/chat/completions",
                json=self._payload(model, messages, config, stream=False),
            )
            response.raise_for_status()
            body = response.json()
            choice = body["choices"][0]
            usage = body.get("usage", {})
            return GenerationResult(
                content=choice["message"]["content"],
                prompt_tokens=int(usage.get("prompt_tokens", 0)),
                completion_tokens=int(usage.get("completion_tokens", 0)),
                finish_reason=choice.get("finish_reason") or "stop",
            )
        except httpx.TimeoutException as exc:
            raise ModelTimeoutError(
                code="model_timeout",
                detail="The model did not respond before the timeout.",
            ) from exc
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
            raise ModelClientError(
                code="model_request_failed",
                detail="The model server could not complete the request.",
            ) from exc

    def stream(
        self, *, model: str, messages: list[ChatMessage], config: GenerationConfig
    ) -> AsyncIterator[str]:
        return self._stream(model=model, messages=messages, config=config)

    async def _stream(
        self, *, model: str, messages: list[ChatMessage], config: GenerationConfig
    ) -> AsyncIterator[str]:
        try:
            async with self._client.stream(
                "POST",
                "/v1/chat/completions",
                json=self._payload(model, messages, config, stream=True),
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        body = json.loads(data)
                        token = body["choices"][0].get("delta", {}).get("content")
                    except (ValueError, KeyError, IndexError, TypeError) as exc:
                        raise ModelProtocolError(
                            code="invalid_model_stream",
                            detail="The model server returned an invalid stream event.",
                        ) from exc
                    if token:
                        yield str(token)
        except httpx.TimeoutException as exc:
            raise ModelTimeoutError(
                code="model_timeout",
                detail="The model stream timed out.",
            ) from exc
        except httpx.HTTPError as exc:
            raise ModelClientError(
                code="model_stream_failed",
                detail="The model server stream failed.",
            ) from exc

    async def health(self) -> bool:
        try:
            response = await self._client.get("/health", timeout=5.0)
            return response.is_success
        except httpx.HTTPError:
            return False

    async def close(self) -> None:
        await self._client.aclose()
