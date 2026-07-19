"""
Google Gemini LLM provider factory.

Creates a Google Gemini LLM instance (Gemini 1.5 Pro, Flash, etc.)
configured from application settings via the livekit-plugins-google package.

Requires GEMINI_API_KEY environment variable.
"""

from __future__ import annotations

from typing import Any

from livekit.plugins import google

from agent.providers.registry import llm_registry
from config.settings import Settings

GEMINI_MODELS = ["gemini-1.5-pro", "gemini-1.5-flash"]


def create(settings: Settings, **overrides: Any) -> google.LLM:
    """
    Create a Google Gemini LLM instance.

    Args:
        settings: Application settings containing LLM model and temperature.
        **overrides: Runtime overrides. Supports 'model'.

    Returns:
        Configured Google LLM plugin instance.
    """
    model = overrides.get("model", settings.llm.model)
    return google.LLM(
        model=model,
        temperature=settings.llm.temperature,
    )


llm_registry.register("gemini", create, models=GEMINI_MODELS)
