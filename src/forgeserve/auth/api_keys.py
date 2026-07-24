"""High-entropy API-key generation and one-way storage helpers."""

from __future__ import annotations

import hashlib
import secrets

API_KEY_PREFIX = "fs_live_"
DISPLAY_PREFIX_LENGTH = 16


def generate_api_key() -> str:
    return API_KEY_PREFIX + secrets.token_urlsafe(32)


def hash_api_key(raw_api_key: str) -> str:
    return hashlib.sha256(raw_api_key.encode("utf-8")).hexdigest()


def display_prefix(raw_api_key: str) -> str:
    return raw_api_key[:DISPLAY_PREFIX_LENGTH]
