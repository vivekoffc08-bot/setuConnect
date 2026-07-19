"""
Abstract base for STT providers.

All STT provider factories follow the same signature:
    def create(settings: Settings, **overrides) -> STTPlugin
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from config.settings import Settings


class BaseSTTProvider(ABC):
    """Abstract base class for STT providers."""

    @abstractmethod
    def get_stt(self, settings: Settings, **overrides: Any) -> Any:
        """
        Create and return an STT plugin instance.

        Args:
            settings: Application settings.
            **overrides: Runtime overrides (e.g., language).

        Returns:
            Configured STT plugin instance.
        """
        ...
