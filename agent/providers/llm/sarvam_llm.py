"""
Sarvam AI LLM provider factory.

Creates a Sarvam LLM instance using livekit-plugins-sarvam.
Sarvam is the PRIMARY LLM provider for this project, offering
state-of-the-art multilingual capabilities for Indian languages.

Available models: sarvam-30b, sarvam-30b-16k, sarvam-105b, sarvam-105b-32k

Requires SARVAM_API_KEY environment variable.
"""

from __future__ import annotations

from typing import Any

from livekit.plugins import sarvam

from agent.providers.registry import llm_registry
from config.settings import Settings

SARVAM_MODELS = ["sarvam-30b", "sarvam-30b-16k", "sarvam-105b", "sarvam-105b-32k"]


def create(settings: Settings, **overrides: Any) -> sarvam.LLM:
    """
    Create a Sarvam AI LLM instance.

    Args:
        settings: Application settings containing LLM model and temperature.
        **overrides: Runtime overrides. Supports 'model'.

    Returns:
        Configured Sarvam LLM plugin instance.
    """
    model = overrides.get("model", settings.llm.model)
    return sarvam.LLM(
        model=model,
        temperature=settings.llm.temperature,
    )


llm_registry.register("sarvam", create, models=SARVAM_MODELS)
