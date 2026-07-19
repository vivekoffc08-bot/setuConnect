"""
Cartesia TTS provider factory.

Creates a Cartesia TTS instance. Known for extremely low latency,
making it ideal for real-time conversational agents.

Requires CARTESIA_API_KEY environment variable.
"""

from __future__ import annotations

from typing import Any

from livekit.plugins import cartesia

from agent.providers.registry import tts_registry
from config.settings import Settings


def create(settings: Settings, **overrides: Any) -> cartesia.TTS:
    """
    Create a Cartesia TTS instance.

    Args:
        settings: Application settings containing TTS voice.
        **overrides: Runtime overrides. Supports 'voice'.

    Returns:
        Configured Cartesia TTS plugin instance.
    """
    voice = overrides.get("voice", settings.tts.voice)
    return cartesia.TTS(
        voice=voice,
    )


tts_registry.register("cartesia", create)
