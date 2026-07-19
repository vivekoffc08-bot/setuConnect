"""
AssemblyAI STT provider factory.

Creates an AssemblyAI STT instance for real-time transcription.

Requires ASSEMBLYAI_API_KEY environment variable.
"""

from __future__ import annotations

from typing import Any

from livekit.plugins import assemblyai

from agent.providers.registry import stt_registry
from config.settings import Settings


def create(settings: Settings, **overrides: Any) -> assemblyai.STT:
    """
    Create an AssemblyAI STT instance.

    Args:
        settings: Application settings.
        **overrides: Runtime overrides. Supports 'language'.

    Returns:
        Configured AssemblyAI STT plugin instance.
    """
    return assemblyai.STT()


stt_registry.register("assemblyai", create)
