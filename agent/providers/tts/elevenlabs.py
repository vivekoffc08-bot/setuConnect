"""
ElevenLabs TTS provider factory.

Creates an ElevenLabs TTS instance with support for voice cloning
and multiple voice IDs. Known for high-quality, natural-sounding speech.

Requires ELEVENLABS_API_KEY environment variable.
"""

from __future__ import annotations

from typing import Any

from livekit.plugins import elevenlabs

from agent.providers.registry import tts_registry
from config.settings import Settings

# Common ElevenLabs voice name → ID mapping for convenience.
# Users can also pass a raw voice_id directly in TTS_VOICE.
VOICE_NAME_MAP: dict[str, str] = {
    "rachel": "21m00Tcm4TlvDq8ikWAM",
    "adam": "pNInz6obpgDQGcFmaJgB",
    "josh": "TxGEqnHWrfWFTfGW9XjX",
    "bella": "EXAVITQu4vr4xnSDxMaL",
    "elli": "MF3mGyEYCl7XYWbV9V6O",
    "sam": "yoZ06aMxZJJ28mfd3POQ",
    "domi": "AZnzlk1XvdvUeBnXmlld",
    "arnold": "VR6AewLTigWG4xSOukaG",
}


def create(settings: Settings, **overrides: Any) -> elevenlabs.TTS:
    """
    Create an ElevenLabs TTS instance.

    Resolves friendly voice names (e.g., "rachel") to voice IDs.
    Falls back to treating the value as a direct voice ID.

    Args:
        settings: Application settings containing TTS voice and model.
        **overrides: Runtime overrides. Supports 'voice'.

    Returns:
        Configured ElevenLabs TTS plugin instance.
    """
    voice_value = overrides.get("voice", settings.tts.voice).lower()
    voice_id = VOICE_NAME_MAP.get(voice_value, voice_value)

    return elevenlabs.TTS(
        voice_id=voice_id,
    )


tts_registry.register("elevenlabs", create)
