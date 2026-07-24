"""Native Ollama inference client.

Ollama exposes an OpenAI-compatible API, but using its native chat endpoint
gives ForgeServe accurate token counts, an explicit keep-alive policy, and a
health check that also verifies the configured model is installed.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

import httpx

from forgeserve.inference.client import GenerationConfig, GenerationResult
from forgeserve.inference.errors import (
    ModelClientError,
    ModelProtocolError,
    ModelTimeoutError,
)
from forgeserve.schemas.chat import ChatMessage


class OllamaInferenceClient:
    """HTTP client for a native Ollama server."""

    def __init__(
        self,
        base_url: str,
        *,
        model_id: str,
        timeout_seconds: float = 180.0,
        keep_alive: str = "10m",
        think: bool = False,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._model_id = model_id
        self._keep_alive = keep_alive
        self._think = think
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=httpx.Timeout(timeout_seconds, connect=10.0),
            transport=transport,
            trust_env=False,
        )

    def _payload(
        self,
        model: str,
        messages: list[ChatMessage],
        config: GenerationConfig,
        *,
        stream: bool,
    ) -> dict[str, object]:
        options: dict[str, object] = {
            "num_predict": config.max_tokens,
            "temperature": config.temperature,
            "top_p": config.top_p,
        }
        if config.stop:
            options["stop"] = config.stop
        return {
            "model": model,
            "messages": [message.model_dump() for message in messages],
            "stream": stream,
            "think": self._think,
            "keep_alive": self._keep_alive,
            "options": options,
        }

    async def complete(
        self, *, model: str, messages: list[ChatMessage], config: GenerationConfig
    ) -> GenerationResult:
        try:
            response = await self._client.post(
                "/api/chat",
                json=self._payload(model, messages, config, stream=False),
            )
            response.raise_for_status()
            body = response.json()
            message = body["message"]
            content = message["content"]
            if not isinstance(content, str):
                raise TypeError("Ollama message content must be a string")
            return GenerationResult(
                content=content,
                prompt_tokens=int(body.get("prompt_eval_count", 0)),
                completion_tokens=int(body.get("eval_count", 0)),
                finish_reason=self._finish_reason(body),
            )
        except httpx.TimeoutException as exc:
            raise ModelTimeoutError(
                code="model_timeout",
                detail="Ollama did not respond before the timeout.",
            ) from exc
        except httpx.HTTPStatusError as exc:
            detail = self._error_detail(exc.response)
            raise ModelClientError(
                code="ollama_request_failed",
                detail=detail,
            ) from exc
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            raise ModelProtocolError(
                code="invalid_ollama_response",
                detail="Ollama returned an invalid chat response.",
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
                "/api/chat",
                json=self._payload(model, messages, config, stream=True),
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    try:
                        body = json.loads(line)
                        if error := body.get("error"):
                            raise ModelClientError(
                                code="ollama_stream_failed",
                                detail=str(error),
                            )
                        message = body.get("message", {})
                        token = message.get("content")
                    except (json.JSONDecodeError, TypeError, AttributeError) as exc:
                        raise ModelProtocolError(
                            code="invalid_ollama_stream",
                            detail="Ollama returned an invalid stream event.",
                        ) from exc
                    if token:
                        yield str(token)
                    if body.get("done"):
                        break
        except httpx.TimeoutException as exc:
            raise ModelTimeoutError(
                code="model_timeout",
                detail="The Ollama stream timed out.",
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise ModelClientError(
                code="ollama_stream_failed",
                detail=self._error_detail(exc.response),
            ) from exc
        except httpx.HTTPError as exc:
            raise ModelClientError(
                code="ollama_stream_failed",
                detail="ForgeServe could not reach the Ollama server.",
            ) from exc

    async def health(self) -> bool:
        try:
            response = await self._client.get("/api/tags", timeout=5.0)
            response.raise_for_status()
            body = response.json()
            installed = {
                str(item.get("name") or item.get("model"))
                for item in body.get("models", [])
                if isinstance(item, dict)
            }
            return self._model_id in installed
        except (httpx.HTTPError, TypeError, ValueError):
            return False

    async def close(self) -> None:
        await self._client.aclose()

    @staticmethod
    def _finish_reason(body: dict[str, object]) -> str:
        reason = body.get("done_reason")
        return "length" if reason == "length" else "stop"

    @staticmethod
    def _error_detail(response: httpx.Response) -> str:
        try:
            detail = response.json().get("error")
        except (ValueError, AttributeError):
            detail = None
        return str(detail or "Ollama could not complete the request.")
