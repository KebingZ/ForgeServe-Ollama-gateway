from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from sqlalchemy import select

from forgeserve.auth.api_keys import display_prefix, generate_api_key, hash_api_key
from forgeserve.auth.principal import Principal
from forgeserve.auth.repository import ApiKeyRepository
from forgeserve.auth.service import APIKeyAuthenticationService
from forgeserve.conversations.repository import ConversationRepository
from forgeserve.conversations.service import ConversationService
from forgeserve.database.models import ApiKey, InferenceRequest, User
from forgeserve.database.session import Database, create_database
from forgeserve.feedback.repository import FeedbackRepository
from forgeserve.feedback.service import FeedbackService
from forgeserve.inference.chat_service import ChatService
from forgeserve.inference.mock_client import MockInferenceClient
from forgeserve.inference.model_registry import ModelRegistry, ModelRuntime
from forgeserve.inference.repository import InferenceRepository
from forgeserve.inference.scheduler import InferenceScheduler
from forgeserve.observability.metrics import InferenceMetrics
from forgeserve.schemas.chat import ChatCompletionRequest, ChatMessage
from forgeserve.schemas.conversation import ConversationCreate
from forgeserve.schemas.feedback import FeedbackCreate


async def create_test_database() -> tuple[Database, str]:
    database = create_database("sqlite+aiosqlite:///:memory:")
    await database.create_tables()
    raw_key = generate_api_key()
    async with database.session_factory() as session:
        session.add(User(id="usr_flow", email="flow@example.com"))
        session.add(
            ApiKey(
                id="key_flow",
                user_id="usr_flow",
                name="integration",
                key_prefix=display_prefix(raw_key),
                key_hash=hash_api_key(raw_key),
                scopes=["chat:write", "models:write"],
                rate_limit_per_minute=50,
            )
        )
        await session.commit()
    return database, raw_key


def create_chat_service(
    database: Database, conversations: ConversationRepository
) -> tuple[ChatService, ModelRegistry]:
    registry = ModelRegistry(
        [
            ModelRuntime(
                id="mock-1.5b-v1",
                backend="mock",
                client=MockInferenceClient(token_delay_seconds=0),
            )
        ],
        active_model_id="mock-1.5b-v1",
    )
    service = ChatService(
        registry=registry,
        scheduler=InferenceScheduler(
            max_concurrency=1,
            max_queue_size=1,
            queue_timeout_seconds=1,
        ),
        repository=InferenceRepository(database.session_factory),
        conversations=conversations,
        metrics=InferenceMetrics(),
        timeout_seconds=2,
    )
    return service, registry


@pytest.mark.integration
@pytest.mark.asyncio
async def test_authenticated_conversation_inference_and_feedback_flow() -> None:
    database, raw_key = await create_test_database()
    registry: ModelRegistry | None = None
    try:
        principal = await APIKeyAuthenticationService(
            ApiKeyRepository(database.session_factory)
        ).authenticate_api_key(raw_key)
        assert principal.user_id == "usr_flow"
        assert principal.rate_limit_per_minute == 50

        conversation_repository = ConversationRepository(database.session_factory)
        conversation_service = ConversationService(conversation_repository)
        conversation = await conversation_service.create(
            payload=ConversationCreate(title="Integration flow"),
            principal=principal,
        )

        chat, registry = create_chat_service(database, conversation_repository)
        response = await chat.complete(
            payload=ChatCompletionRequest(
                stream=False,
                conversation_id=conversation.id,
                messages=[ChatMessage(role="user", content="What is backpressure?")],
            ),
            principal=principal,
            request_id="req_flow",
        )
        assert response.finish_reason == "stop"
        assert "mock response" in response.content

        stored = await conversation_service.get(
            conversation_id=conversation.id,
            principal=principal,
        )
        assert [message.role for message in stored.messages] == ["user", "assistant"]

        feedback = await FeedbackService(FeedbackRepository(database.session_factory)).submit(
            request_id="req_flow",
            payload=FeedbackCreate(rating="up", reason="helpful"),
            principal=principal,
        )
        assert feedback.rating == "up"

        async with database.session_factory() as session:
            inference = await session.scalar(
                select(InferenceRequest).where(InferenceRequest.id == "req_flow")
            )
            assert inference is not None
            assert inference.status == "completed"
            assert inference.completed_at is not None
    finally:
        if registry is not None:
            await registry.close()
        await database.close()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_streaming_flow_persists_completion() -> None:
    database, _ = await create_test_database()
    conversations = ConversationRepository(database.session_factory)
    chat, registry = create_chat_service(database, conversations)
    principal = Principal("usr_flow", "key_flow", frozenset({"chat:write"}))
    try:
        source: AsyncIterator = chat.stream(
            payload=ChatCompletionRequest(
                stream=True,
                messages=[ChatMessage(role="user", content="Stream this")],
            ),
            principal=principal,
            request_id="req_stream_flow",
        )
        events = [event async for event in source]
        assert events[-1].event == "completed"
        assert any(event.event == "token" for event in events)
        assert any(event.event == "usage" for event in events)

        async with database.session_factory() as session:
            inference = await session.get(InferenceRequest, "req_stream_flow")
            assert inference is not None
            assert inference.status == "completed"
            assert inference.first_token_at is not None
    finally:
        await registry.close()
        await database.close()
