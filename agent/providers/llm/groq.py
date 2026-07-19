"""
Groq LLM provider factory.

Creates a Groq LLM instance (Llama3, Mixtral, etc.)
configured from application settings. Groq provides
extremely fast inference speeds.

Requires GROQ_API_KEY environment variable.
"""

from __future__ import annotations

from typing import Any

from livekit.plugins import groq

from agent.providers.registry import llm_registry
from config.settings import Settings

GROQ_MODELS = ["llama3-70b-8192", "mixtral-8x7b-32768"]


def create(settings: Settings, **overrides: Any) -> groq.LLM:
    """
    Create a Groq LLM instance.

    Args:
        settings: Application settings containing LLM model and temperature.
        **overrides: Runtime overrides. Supports 'model'.

    Returns:
        Configured Groq LLM plugin instance.
    """
    model = overrides.get("model", settings.llm.model)
    return groq.LLM(
        model=model,
        temperature=settings.llm.temperature,
    )


llm_registry.register("groq", create, models=GROQ_MODELS)
