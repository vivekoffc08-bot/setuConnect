"""
Abstract base for LLM providers.

All LLM provider factories follow the same signature:
    def create(settings: Settings, **overrides) -> LLMPlugin
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from config.settings import Settings


class BaseLLMProvider(ABC):
    """Abstract base class for LLM providers."""

    @abstractmethod
    def get_llm(self, settings: Settings, **overrides: Any) -> Any:
        """
        Create and return an LLM plugin instance.

        Args:
            settings: Application settings.
            **overrides: Runtime overrides (e.g., model).

        Returns:
            Configured LLM plugin instance.
        """
        ...

    @abstractmethod
    def available_models(self) -> list[str]:
        """Return list of available model identifiers."""
        ...
