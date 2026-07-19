"""
Azure TTS provider factory.

Creates an Azure Speech Services TTS instance.

Requires AZURE_SPEECH_KEY and AZURE_SPEECH_REGION environment variables.
"""

from __future__ import annotations

from typing import Any

from livekit.plugins import azure

from agent.providers.registry import tts_registry
from config.settings import Settings


def create(settings: Settings, **overrides: Any) -> azure.TTS:
    """
    Create an Azure TTS instance.

    Args:
        settings: Application settings containing TTS voice.
        **overrides: Runtime overrides. Supports 'voice'.

    Returns:
        Configured Azure TTS plugin instance.
    """
    voice = overrides.get("voice", settings.tts.voice)
    return azure.TTS(
        voice=voice,
    )


tts_registry.register("azure", create)
