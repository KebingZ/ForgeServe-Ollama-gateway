from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class StreamingAccumulator:
    """Track streamed text without leaking transport details into model clients."""

    _parts: list[str] = field(default_factory=list)
    _seen_first_token: bool = False

    def append(self, token: str) -> bool:
        """Append a token and return True only for the first non-empty token."""

        if not token:
            return False
        self._parts.append(token)
        if not self._seen_first_token:
            self._seen_first_token = True
            return True
        return False

    @property
    def content(self) -> str:
        return "".join(self._parts)

    @property
    def estimated_tokens(self) -> int:
        return max(1, len(self.content) // 4) if self.content else 0
