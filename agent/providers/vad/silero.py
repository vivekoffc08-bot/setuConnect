"""
Silero VAD provider factory.

Creates a Silero Voice Activity Detection instance.
Silero VAD is the standard, production-ready VAD used
in LiveKit Agents for detecting speech segments and
managing turn-taking. Always enabled, not user configurable.
"""

from __future__ import annotations

from typing import Any

from livekit.plugins import silero

from agent.providers.registry import vad_registry
from config.settings import Settings


def create(settings: Settings, **overrides: Any) -> silero.VAD:
    """
    Create a Silero VAD instance.

    Args:
        settings: Application settings (currently unused but
                  kept for interface consistency).
        **overrides: Runtime overrides (unused for VAD).

    Returns:    
        Loaded Silero VAD model instance.
    """
    return silero.VAD.load(
        activation_threshold=0.65,
        min_silence_duration=0.55,
        min_speech_duration=0.15,
    )


vad_registry.register("silero", create)
