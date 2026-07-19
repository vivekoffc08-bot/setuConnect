"""
Azure Speech STT provider factory.

Creates an Azure Speech Services STT instance.

Requires AZURE_SPEECH_KEY and AZURE_SPEECH_REGION environment variables.
"""

from __future__ import annotations

from typing import Any

from livekit.plugins import azure

from agent.providers.registry import stt_registry
from config.settings import Settings


def create(settings: Settings, **overrides: Any) -> azure.STT:
    """
    Create an Azure STT instance.

    Args:
        settings: Application settings.
        **overrides: Runtime overrides. Supports 'language'.

    Returns:
        Configured Azure STT plugin instance.
    """
    language = overrides.get("language", settings.stt.language)
    return azure.STT(
        languages=[language],
    )


stt_registry.register("azure", create)
