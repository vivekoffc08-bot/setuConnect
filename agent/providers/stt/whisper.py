"""
OpenAI Whisper STT provider factory.

Creates an OpenAI Whisper STT instance for speech recognition.
Uses the OpenAI plugin's STT class which wraps the Whisper API.

Requires OPENAI_API_KEY environment variable.
"""

from __future__ import annotations

from typing import Any

from livekit.plugins import openai

from agent.providers.registry import stt_registry
from config.settings import Settings


def create(settings: Settings, **overrides: Any) -> openai.STT:
    """
    Create an OpenAI Whisper STT instance.

    Args:
        settings: Application settings.
        **overrides: Runtime overrides. Supports 'language'.

    Returns:
        Configured OpenAI STT (Whisper) plugin instance.
    """
    language = overrides.get("language", settings.stt.language)
    return openai.STT(
        language=language,
    )


stt_registry.register("whisper", create)
