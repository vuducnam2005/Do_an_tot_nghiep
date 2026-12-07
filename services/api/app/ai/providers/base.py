from __future__ import annotations

from typing import Protocol

from app.ai.schemas import AiProviderStatus


class AiProvider(Protocol):
    """Provider abstraction allowing Gemini or mock/alternative providers without lock-in."""

    @property
    def provider_name(self) -> str:
        ...

    @property
    def model_name(self) -> str:
        ...

    @property
    def is_configured(self) -> bool:
        ...

    def get_status(self) -> AiProviderStatus:
        ...

    def generate_insight(self, system_prompt: str, user_prompt: str) -> str:
        ...
