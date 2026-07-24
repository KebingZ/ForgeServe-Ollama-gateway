from __future__ import annotations

from datetime import datetime
from typing import Literal

from forgeserve.schemas.common import APIModel


class ModelRead(APIModel):
    id: str
    backend: str
    status: Literal["active", "standby", "unavailable"]
    healthy: bool


class ModelActivationResponse(APIModel):
    model_id: str
    previous_model_id: str
    status: Literal["active"]
    activated_at: datetime
