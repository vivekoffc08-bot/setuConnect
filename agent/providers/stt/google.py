"""
Google Cloud STT provider factory.

Creates a Google Cloud Speech-to-Text instance
via the livekit-plugins-google package.

Requires GOOGLE_APPLICATION_CREDENTIALS environment variable.
"""

from __future__ import annotations

from typing import Any

from livekit.plugins import google

from agent.providers.registry import stt_registry
from config.settings import Settings


def create(settings: Settings, **overrides: Any) -> google.STT:
    """
    Create a Google Cloud STT instance.

    Args:
        settings: Application settings.
        **overrides: Runtime overrides. Supports 'language'.

    Returns:
        Configured Google STT plugin instance.
    """
    language = overrides.get("language", settings.stt.language)
    return google.STT(
        languages=[language],
    )


stt_registry.register("google", create)
