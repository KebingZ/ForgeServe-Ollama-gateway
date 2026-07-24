from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime

from forgeserve.auth.principal import Principal
from forgeserve.conversations.repository import ConversationRepository
from forgeserve.errors import ServiceError
from forgeserve.inference.circuit_breaker import CircuitBreaker
from forgeserve.inference.client import GenerationConfig
from forgeserve.inference.model_registry import ModelRegistry, ModelRuntime
from forgeserve.inference.repository import InferenceRepository
from forgeserve.inference.scheduler import InferenceScheduler
from forgeserve.inference.streaming import StreamingAccumulator
from forgeserve.observability.metrics import InferenceMetrics
from forgeserve.schemas.chat import (
    ChatCompletionRequest,
    ChatCompletionResponse,
    ChatMessage,
    StreamEvent,
    TokenUsage,
)


class ChatService:
    def __init__(
        self,
        *,
        registry: ModelRegistry,
        scheduler: InferenceScheduler,
        repository: InferenceRepository,
        conversations: ConversationRepository,
        metrics: InferenceMetrics,
        timeout_seconds: float,
    ) -> None:
        self._registry = registry
        self._scheduler = scheduler
        self._repository = repository
        self._conversations = conversations
        self._metrics = metrics
        self._timeout = timeout_seconds
        self._breakers: dict[str, CircuitBreaker] = {}

    async def complete(
        self,
        *,
        payload: ChatCompletionRequest,
        principal: Principal,
        request_id: str,
    ) -> ChatCompletionResponse:
        runtime, messages, config = await self._prepare(payload, principal)
        prompt_tokens = self._estimate_tokens(messages)
        await self._repository.create(
            request_id=request_id,
            user_id=principal.user_id,
            api_key_id=principal.api_key_id,
            conversation_id=payload.conversation_id,
            model_version=runtime.id,
            prompt_tokens=prompt_tokens,
        )
        started = time.monotonic()
        metrics_started = False
        try:
            async with self._scheduler.slot(request_id) as queue_seconds:
                self._metrics.observe_queue(runtime.id, queue_seconds)
                self._metrics.started()
                metrics_started = True
                await self._repository.mark_started(request_id)
                breaker = self._breaker(runtime.id)
                await breaker.before_call()
                try:
                    result = await asyncio.wait_for(
                        runtime.client.complete(
                            model=runtime.id,
                            messages=messages,
                            config=config,
                        ),
                        timeout=self._timeout,
                    )
                except Exception:
                    await breaker.record_failure()
                    raise
                await breaker.record_success()

                usage = TokenUsage(
                    prompt_tokens=result.prompt_tokens or prompt_tokens,
                    completion_tokens=result.completion_tokens,
                    total_tokens=(result.prompt_tokens or prompt_tokens) + result.completion_tokens,
                )
                await self._repository.complete(
                    request_id,
                    response_text=result.content,
                    completion_tokens=usage.completion_tokens,
                    finish_reason=result.finish_reason,
                )
                await self._persist_assistant(payload, principal, result.content)
                self._metrics.finished(
                    model=runtime.id,
                    outcome="success",
                    duration=time.monotonic() - started,
                    tokens=usage.completion_tokens,
                )
                metrics_started = False
                return ChatCompletionResponse(
                    request_id=request_id,
                    model=runtime.id,
                    content=result.content,
                    usage=usage,
                    finish_reason=self._finish_reason(result.finish_reason),
                    created_at=datetime.now(UTC),
                )
        except asyncio.CancelledError:
            await self._repository.mark_cancelled(request_id)
            if metrics_started:
                self._metrics.finished(
                    model=runtime.id,
                    outcome="cancelled",
                    duration=time.monotonic() - started,
                )
            raise
        except ServiceError as exc:
            await self._repository.fail(request_id, error_code=exc.code)
            if metrics_started:
                self._metrics.finished(
                    model=runtime.id,
                    outcome="error",
                    duration=time.monotonic() - started,
                )
            raise
        except TimeoutError as exc:
            await self._repository.fail(request_id, error_code="model_timeout")
            if metrics_started:
                self._metrics.finished(
                    model=runtime.id,
                    outcome="timeout",
                    duration=time.monotonic() - started,
                )
            from forgeserve.errors import ModelTimeoutError

            raise ModelTimeoutError(
                code="model_timeout",
                detail="The model did not respond before the timeout.",
            ) from exc
        except Exception:
            await self._repository.fail(request_id, error_code="internal_error")
            if metrics_started:
                self._metrics.finished(
                    model=runtime.id,
                    outcome="error",
                    duration=time.monotonic() - started,
                )
            raise

    def stream(
        self,
        *,
        payload: ChatCompletionRequest,
        principal: Principal,
        request_id: str,
    ) -> AsyncIterator[StreamEvent]:
        return self._stream(payload=payload, principal=principal, request_id=request_id)

    async def _stream(
        self,
        *,
        payload: ChatCompletionRequest,
        principal: Principal,
        request_id: str,
    ) -> AsyncIterator[StreamEvent]:
        runtime: ModelRuntime | None = None
        started = time.monotonic()
        created = False
        metrics_started = False
        try:
            runtime, messages, config = await self._prepare(payload, principal)
            prompt_tokens = self._estimate_tokens(messages)
            await self._repository.create(
                request_id=request_id,
                user_id=principal.user_id,
                api_key_id=principal.api_key_id,
                conversation_id=payload.conversation_id,
                model_version=runtime.id,
                prompt_tokens=prompt_tokens,
            )
            created = True
            accumulator = StreamingAccumulator()
            async with self._scheduler.slot(request_id) as queue_seconds:
                self._metrics.observe_queue(runtime.id, queue_seconds)
                self._metrics.started()
                metrics_started = True
                await self._repository.mark_started(request_id)
                breaker = self._breaker(runtime.id)
                await breaker.before_call()
                try:
                    async with asyncio.timeout(self._timeout):
                        async for token in runtime.client.stream(
                            model=runtime.id,
                            messages=messages,
                            config=config,
                        ):
                            if accumulator.append(token):
                                await self._repository.mark_first_token(request_id)
                                self._metrics.first_token(runtime.id, time.monotonic() - started)
                            yield StreamEvent(
                                event="token",
                                data={"request_id": request_id, "token": token},
                            )
                except Exception:
                    await breaker.record_failure()
                    raise
                await breaker.record_success()

                content = accumulator.content
                completion_tokens = accumulator.estimated_tokens
                usage = TokenUsage(
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    total_tokens=prompt_tokens + completion_tokens,
                )
                await self._repository.complete(
                    request_id,
                    response_text=content,
                    completion_tokens=completion_tokens,
                    finish_reason="stop",
                )
                await self._persist_assistant(payload, principal, content)
                yield StreamEvent(event="usage", data=usage.model_dump())
                yield StreamEvent(
                    event="completed",
                    data={"request_id": request_id, "finish_reason": "stop"},
                )
                self._metrics.finished(
                    model=runtime.id,
                    outcome="success",
                    duration=time.monotonic() - started,
                    tokens=completion_tokens,
                )
                metrics_started = False
        except asyncio.CancelledError:
            if created:
                await self._repository.mark_cancelled(request_id)
            if metrics_started and runtime is not None:
                self._metrics.finished(
                    model=runtime.id,
                    outcome="cancelled",
                    duration=time.monotonic() - started,
                )
            raise
        except ServiceError as exc:
            if created:
                await self._repository.fail(request_id, error_code=exc.code)
            if metrics_started and runtime is not None:
                self._metrics.finished(
                    model=runtime.id,
                    outcome="error",
                    duration=time.monotonic() - started,
                )
            yield StreamEvent(
                event="error",
                data={
                    "request_id": request_id,
                    "code": exc.code,
                    "detail": exc.detail,
                    "retryable": True,
                },
            )
        except TimeoutError:
            if created:
                await self._repository.fail(request_id, error_code="model_timeout")
            if metrics_started and runtime is not None:
                self._metrics.finished(
                    model=runtime.id,
                    outcome="timeout",
                    duration=time.monotonic() - started,
                )
            yield StreamEvent(
                event="error",
                data={
                    "request_id": request_id,
                    "code": "model_timeout",
                    "detail": "The model stream timed out.",
                    "retryable": True,
                },
            )
        except Exception:
            if created:
                await self._repository.fail(request_id, error_code="internal_error")
            if metrics_started and runtime is not None:
                self._metrics.finished(
                    model=runtime.id,
                    outcome="error",
                    duration=time.monotonic() - started,
                )
            yield StreamEvent(
                event="error",
                data={
                    "request_id": request_id,
                    "code": "internal_error",
                    "detail": "An unexpected inference error occurred.",
                    "retryable": False,
                },
            )

    async def cancel(self, *, request_id: str, principal: Principal) -> bool:
        owner = await self._repository.owner(request_id)
        if owner is None or owner != principal.user_id:
            return False
        return await self._scheduler.cancel(request_id)

    async def _prepare(
        self, payload: ChatCompletionRequest, principal: Principal
    ) -> tuple[ModelRuntime, list[ChatMessage], GenerationConfig]:
        runtime = self._registry.resolve(payload.model)
        if payload.conversation_id is not None:
            conversation = await self._conversations.get_for_user(
                conversation_id=payload.conversation_id,
                user_id=principal.user_id,
            )
            if conversation is None:
                from forgeserve.errors import NotFoundError

                raise NotFoundError(
                    code="conversation_not_found",
                    detail="The conversation was not found.",
                )
            latest_user = next(
                (message for message in reversed(payload.messages) if message.role == "user"),
                None,
            )
            if latest_user is not None:
                await self._conversations.add_message(
                    conversation_id=payload.conversation_id,
                    user_id=principal.user_id,
                    role="user",
                    content=latest_user.content,
                )
        return (
            runtime,
            payload.messages,
            GenerationConfig(
                max_tokens=payload.max_tokens,
                temperature=payload.temperature,
                top_p=payload.top_p,
                stop=payload.stop,
            ),
        )

    async def _persist_assistant(
        self, payload: ChatCompletionRequest, principal: Principal, content: str
    ) -> None:
        if payload.conversation_id is not None and content:
            await self._conversations.add_message(
                conversation_id=payload.conversation_id,
                user_id=principal.user_id,
                role="assistant",
                content=content,
            )

    def _breaker(self, model_id: str) -> CircuitBreaker:
        return self._breakers.setdefault(model_id, CircuitBreaker())

    @staticmethod
    def _estimate_tokens(messages: list[ChatMessage]) -> int:
        return sum(ChatService._estimate_text_tokens(item.content) for item in messages)

    @staticmethod
    def _estimate_text_tokens(text: str) -> int:
        return max(1, len(text) // 4) if text else 0

    @staticmethod
    def _finish_reason(value: str) -> str:
        return value if value in {"stop", "length", "cancelled", "error"} else "stop"
