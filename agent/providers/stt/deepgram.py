"""
Deepgram STT provider factory.

Creates a Deepgram STT instance using the Nova-2 model.
Deepgram is the PRIMARY STT provider, chosen for excellent
Indian English support and low-latency streaming.

Requires DEEPGRAM_API_KEY environment variable.
"""

from __future__ import annotations

from typing import Any

from livekit.plugins import deepgram

from agent.providers.registry import stt_registry
from config.settings import Settings


def create(settings: Settings, **overrides: Any) -> deepgram.STT:
    """
    Create a Deepgram STT instance.

    Args:
        settings: Application settings containing STT model and language.
        **overrides: Runtime overrides. Supports 'language'.

    Returns:
        Configured Deepgram STT plugin instance.
    """
    language = overrides.get("language", settings.stt.language)
    return deepgram.STT(
        model=settings.stt.model,
        language=language,
    )


stt_registry.register("deepgram", create)
