"""
Abstract base for VAD providers.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from config.settings import Settings


class BaseVADProvider(ABC):
    """Abstract base class for VAD providers."""

    @abstractmethod
    def get_vad(self, settings: Settings, **overrides: Any) -> Any:
        """
        Create and return a VAD plugin instance.

        Args:
            settings: Application settings.
            **overrides: Runtime overrides.

        Returns:
            Configured VAD plugin instance.
        """
        ...
