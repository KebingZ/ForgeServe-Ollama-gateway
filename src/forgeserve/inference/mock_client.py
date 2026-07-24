from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from forgeserve.inference.client import GenerationConfig, GenerationResult
from forgeserve.schemas.chat import ChatMessage


class MockInferenceClient:
    """Deterministic, GPU-free model used for local development and CI."""

    def __init__(self, *, token_delay_seconds: float = 0.02) -> None:
        self._delay = token_delay_seconds

    @staticmethod
    def _answer(messages: list[ChatMessage]) -> str:
        prompt = next(
            (message.content for message in reversed(messages) if message.role == "user"),
            "your request",
        )
        return (
            "ForgeServe mock response: I received "
            f"'{prompt[:120]}'. Configure Ollama or vLLM for real inference."
        )

    async def complete(
        self, *, model: str, messages: list[ChatMessage], config: GenerationConfig
    ) -> GenerationResult:
        await asyncio.sleep(self._delay)
        answer = self._answer(messages)
        words = answer.split()
        limited = " ".join(words[: config.max_tokens])
        return GenerationResult(
            content=limited,
            prompt_tokens=sum(max(1, len(message.content) // 4) for message in messages),
            completion_tokens=len(limited.split()),
            finish_reason="length" if len(words) > config.max_tokens else "stop",
        )

    def stream(
        self, *, model: str, messages: list[ChatMessage], config: GenerationConfig
    ) -> AsyncIterator[str]:
        return self._stream(messages=messages, max_tokens=config.max_tokens)

    async def _stream(self, *, messages: list[ChatMessage], max_tokens: int) -> AsyncIterator[str]:
        words = self._answer(messages).split()[:max_tokens]
        for index, word in enumerate(words):
            await asyncio.sleep(self._delay)
            yield word if index == 0 else f" {word}"

    async def health(self) -> bool:
        return True

    async def close(self) -> None:
        return None
