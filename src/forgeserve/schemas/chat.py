from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, field_validator

from forgeserve.schemas.common import APIModel

MessageRole = Literal["system", "user", "assistant", "tool"]
NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class ChatMessage(APIModel):
    role: MessageRole
    content: NonEmptyText


class ChatCompletionRequest(APIModel):
    model: str | None = None
    conversation_id: str | None = None
    messages: list[ChatMessage] = Field(min_length=1, max_length=100)
    stream: bool = True
    max_tokens: int = Field(default=256, ge=1, le=4096)
    temperature: float = Field(default=0.7, ge=0, le=2)
    top_p: float = Field(default=0.95, gt=0, le=1)
    stop: list[str] = Field(default_factory=list, max_length=8)

    @field_validator("stop")
    @classmethod
    def validate_stop_sequences(cls, values: list[str]) -> list[str]:
        if any(not value or len(value) > 100 for value in values):
            raise ValueError("stop sequences must contain between 1 and 100 characters")
        return values


class TokenUsage(APIModel):
    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)
    total_tokens: int = Field(ge=0)


class ChatCompletionResponse(APIModel):
    request_id: str
    model: str
    content: str
    usage: TokenUsage
    finish_reason: Literal["stop", "length", "cancelled", "error"]
    created_at: datetime


class CancellationResponse(APIModel):
    request_id: str
    cancelled: bool


class StreamEvent(APIModel):
    event: Literal["token", "usage", "completed", "error"]
    data: dict[str, object]
    event_id: str | None = None
    retry_ms: int | None = Field(default=None, ge=0)
