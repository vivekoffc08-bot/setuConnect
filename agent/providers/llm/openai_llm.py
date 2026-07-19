"""
OpenAI LLM provider factory.

Creates an OpenAI LLM instance (GPT-4o, GPT-4o-mini, etc.)
configured from application settings.

Requires OPENAI_API_KEY environment variable.
"""

from __future__ import annotations

from typing import Any

from livekit.plugins import openai

from agent.providers.registry import llm_registry
from config.settings import Settings

OPENAI_MODELS = ["gpt-4o", "gpt-4o-mini", "gpt-4-turbo"]


def create(settings: Settings, **overrides: Any) -> openai.LLM:
    """
    Create an OpenAI LLM instance.

    Args:
        settings: Application settings containing LLM model and temperature.
        **overrides: Runtime overrides. Supports 'model'.

    Returns:
        Configured OpenAI LLM plugin instance.
    """
    model = overrides.get("model", settings.llm.model)
    return openai.LLM(
        model=model,
        temperature=settings.llm.temperature,
        api_key=settings.keys.openai_api_key,
        base_url=settings.keys.openai_base_url,
    )


llm_registry.register("openai", create, models=OPENAI_MODELS)
