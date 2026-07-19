"""
Google Cloud TTS provider factory.

Creates a Google Cloud Text-to-Speech instance
via the livekit-plugins-google package.

Requires GOOGLE_APPLICATION_CREDENTIALS environment variable.
"""

from __future__ import annotations

from typing import Any

from livekit.plugins import google

from agent.providers.registry import tts_registry
from config.settings import Settings


def create(settings: Settings, **overrides: Any) -> google.TTS:
    """
    Create a Google Cloud TTS instance.

    Args:
        settings: Application settings containing TTS voice.
        **overrides: Runtime overrides. Supports 'voice'.

    Returns:
        Configured Google TTS plugin instance.
    """
    voice = overrides.get("voice", settings.tts.voice)
    return google.TTS(
        voice_name=voice,
    )


tts_registry.register("google", create)
