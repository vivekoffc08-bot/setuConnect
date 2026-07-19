"""
Anthropic LLM provider factory.

Creates an Anthropic LLM instance (Claude 3.5 Sonnet, Claude 3 Haiku, etc.)
configured from application settings.

Requires ANTHROPIC_API_KEY environment variable.
"""

from __future__ import annotations

from typing import Any

from livekit.plugins import anthropic

from agent.providers.registry import llm_registry
from config.settings import Settings

ANTHROPIC_MODELS = ["claude-3-5-sonnet-latest", "claude-3-haiku-20240307"]


def create(settings: Settings, **overrides: Any) -> anthropic.LLM:
    """
    Create an Anthropic LLM instance.

    Args:
        settings: Application settings containing LLM model and temperature.
        **overrides: Runtime overrides. Supports 'model'.

    Returns:
        Configured Anthropic LLM plugin instance.
    """
    model = overrides.get("model", settings.llm.model)
    return anthropic.LLM(
        model=model,
        temperature=settings.llm.temperature,
    )


llm_registry.register("anthropic", create, models=ANTHROPIC_MODELS)
