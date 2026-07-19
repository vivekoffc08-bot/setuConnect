"""
Abstract base for TTS providers.

All TTS provider factories follow the same signature:
    def create(settings: Settings, **overrides) -> TTSPlugin
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from config.settings import Settings


class BaseTTSProvider(ABC):
    """Abstract base class for TTS providers."""

    @abstractmethod
    def get_tts(self, settings: Settings, **overrides: Any) -> Any:
        """
        Create and return a TTS plugin instance.

        Args:
            settings: Application settings.
            **overrides: Runtime overrides (e.g., voice, model).

        Returns:
            Configured TTS plugin instance.
        """
        ...
