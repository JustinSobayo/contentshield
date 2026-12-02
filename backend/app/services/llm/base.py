from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class ChatMessage:
    role: str  # system | user | assistant
    content: str


@dataclass
class GenerationResult:
    text: str
    model_id: str
    backend: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_ms: float | None = None
    extra: dict[str, Any] = field(default_factory=dict)


class LLMBackend(Protocol):
    """Stable interface so the app does not depend on a specific runtime."""

    backend_name: str
    model_id: str

    def generate(
        self,
        messages: list[ChatMessage],
        *,
        max_tokens: int = 1024,
        temperature: float = 0.1,
    ) -> GenerationResult:
        ...
