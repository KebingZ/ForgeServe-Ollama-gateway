from __future__ import annotations

import json

import httpx
import pytest

from forgeserve.inference.client import GenerationConfig
from forgeserve.inference.ollama_client import OllamaInferenceClient
from forgeserve.schemas.chat import ChatMessage


def config() -> GenerationConfig:
    return GenerationConfig(
        max_tokens=64,
        temperature=0.2,
        top_p=0.9,
        stop=[],
    )


@pytest.mark.asyncio
async def test_complete_maps_native_ollama_response() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/chat"
        payload = json.loads(request.content)
        assert payload["model"] == "qwen3:1.7b"
        assert payload["stream"] is False
        assert payload["think"] is False
        assert payload["keep_alive"] == "10m"
        return httpx.Response(
            200,
            json={
                "message": {"role": "assistant", "content": "A real model response."},
                "done": True,
                "done_reason": "stop",
                "prompt_eval_count": 12,
                "eval_count": 5,
            },
        )

    client = OllamaInferenceClient(
        "http://ollama.test",
        model_id="qwen3:1.7b",
        transport=httpx.MockTransport(handler),
    )
    try:
        result = await client.complete(
            model="qwen3:1.7b",
            messages=[ChatMessage(role="user", content="Hello")],
            config=config(),
        )
    finally:
        await client.close()

    assert result.content == "A real model response."
    assert result.prompt_tokens == 12
    assert result.completion_tokens == 5
    assert result.finish_reason == "stop"


@pytest.mark.asyncio
async def test_stream_decodes_ollama_ndjson() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/chat"
        content = "\n".join(
            [
                json.dumps({"message": {"content": "Hello"}, "done": False}),
                json.dumps({"message": {"content": " world"}, "done": False}),
                json.dumps({"message": {"content": ""}, "done": True}),
            ]
        )
        return httpx.Response(200, content=content)

    client = OllamaInferenceClient(
        "http://ollama.test",
        model_id="qwen3:1.7b",
        transport=httpx.MockTransport(handler),
    )
    try:
        source = client.stream(
            model="qwen3:1.7b",
            messages=[ChatMessage(role="user", content="Hello")],
            config=config(),
        )
        tokens = [token async for token in source]
    finally:
        await client.close()

    assert tokens == ["Hello", " world"]


@pytest.mark.asyncio
async def test_health_requires_configured_model_to_be_installed() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/tags"
        return httpx.Response(
            200,
            json={
                "models": [
                    {"name": "qwen3:1.7b"},
                    {"name": "qwen3.5:0.8b"},
                ]
            },
        )

    client = OllamaInferenceClient(
        "http://ollama.test",
        model_id="qwen3:1.7b",
        transport=httpx.MockTransport(handler),
    )
    try:
        assert await client.health() is True
    finally:
        await client.close()
