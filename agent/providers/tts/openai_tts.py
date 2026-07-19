"""
OpenAI TTS provider factory.

Creates an OpenAI TTS instance (tts-1, tts-1-hd, gpt-4o-mini-tts).
Good balance of quality and latency.

Requires OPENAI_API_KEY environment variable.
"""

from __future__ import annotations

from typing import Any

from livekit.plugins import openai

from agent.providers.registry import tts_registry
from config.settings import Settings


def create(settings: Settings, **overrides: Any) -> openai.TTS:
    """
    Create an OpenAI TTS instance.

    Args:
        settings: Application settings containing TTS model and voice.
        **overrides: Runtime overrides. Supports 'voice'.

    Returns:
        Configured OpenAI TTS plugin instance.
    """
    voice = overrides.get("voice", settings.tts.voice)
    return openai.TTS(
        voice=voice,
    )


tts_registry.register("openai", create)
