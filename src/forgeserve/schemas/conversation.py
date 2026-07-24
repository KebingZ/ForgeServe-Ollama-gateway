from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from forgeserve.schemas.common import APIModel

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Content = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100_000)]


class ConversationCreate(APIModel):
    title: Title | None = None


class ConversationSummary(APIModel):
    id: str
    title: str | None
    message_count: int = Field(default=0, ge=0)
    created_at: datetime
    updated_at: datetime


class MessageCreate(APIModel):
    role: Literal["system", "user", "assistant", "tool"]
    content: Content


class MessageRead(APIModel):
    id: str
    conversation_id: str
    role: str
    content: str
    created_at: datetime


class ConversationDetail(ConversationSummary):
    messages: list[MessageRead] = Field(default_factory=list)
