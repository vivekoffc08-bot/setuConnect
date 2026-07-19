"""
Sarvam AI TTS provider factory.

Creates a Sarvam TTS instance using the bulbul:v3 model.
Sarvam is the PRIMARY TTS provider, specializing in Indian
languages with natural-sounding speech and low latency.

Default voice: shreya (Indian female voice)

Requires SARVAM_API_KEY environment variable.
"""

from __future__ import annotations

from typing import Any

from livekit.plugins import sarvam

from agent.providers.registry import tts_registry
from config.settings import Settings


def create(settings: Settings, **overrides: Any) -> sarvam.TTS:
    """
    Create a Sarvam AI TTS instance.

    Args:
        settings: Application settings containing TTS voice and model.
        **overrides: Runtime overrides. Supports 'voice', 'model'.

    Returns:
        Configured Sarvam TTS plugin instance.
    """
    voice = overrides.get("voice", settings.tts.voice)
    model = overrides.get("model", settings.tts.model)
    return sarvam.TTS(
        model=model,
        speaker=voice,
    )


tts_registry.register("sarvam", create)
