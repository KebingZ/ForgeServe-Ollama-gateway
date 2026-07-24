from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Principal:
    """Authenticated identity; the raw API key never crosses this boundary."""

    user_id: str
    api_key_id: str
    scopes: frozenset[str]
    rate_limit_per_minute: int | None = None
