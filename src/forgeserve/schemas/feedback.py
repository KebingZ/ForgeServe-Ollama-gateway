from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import StringConstraints

from forgeserve.schemas.common import APIModel


class FeedbackCreate(APIModel):
    rating: Literal["up", "down"]
    reason: Literal["helpful", "incorrect", "unsafe", "slow", "other"] | None = None
    comment: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
        | None
    ) = None


class FeedbackRead(APIModel):
    id: str
    request_id: str
    rating: str
    reason: str | None
    comment: str | None
    created_at: datetime
