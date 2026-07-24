from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class APIModel(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


class CursorPage[T](APIModel):
    items: list[T]
    next_cursor: str | None = None
