"""
Sarvam AI STT provider factory.

Creates a Sarvam STT instance using the saaras:v3 model.
Sarvam STT supports multiple Indian languages and 'unknown' for auto-detection.

Requires SARVAM_API_KEY environment variable.
"""

from __future__ import annotations

from typing import Any

from livekit.plugins import sarvam

from agent.providers.registry import stt_registry
from config.settings import Settings


def create(settings: Settings, **overrides: Any) -> sarvam.STT:
    """
    Create a Sarvam STT instance.

    Args:
        settings: Application settings containing STT model and language.
        **overrides: Runtime overrides. Supports 'language', 'model'.

    Returns:
        Configured Sarvam STT plugin instance.
    """
    language = overrides.get("language", settings.stt.language)
    model = overrides.get("model", settings.stt.model)
    return sarvam.STT(
        model=model,
        language=language,
    )


stt_registry.register("sarvam", create)
