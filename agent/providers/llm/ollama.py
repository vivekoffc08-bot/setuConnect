"""
Ollama LLM provider factory.

Uses the OpenAI-compatible API exposed by Ollama at localhost:11434/v1.
This allows any locally-running Ollama model to work as an LLM provider
without a dedicated LiveKit plugin.

No API key required — Ollama runs locally.
"""

from __future__ import annotations

from typing import Any

from livekit.plugins import openai

from agent.providers.registry import llm_registry
from config.settings import Settings

# Ollama models are user-specified; empty list means user types model name
OLLAMA_MODELS: list[str] = []


def create(settings: Settings, **overrides: Any) -> openai.LLM:
    """
    Create an Ollama LLM instance via OpenAI-compatible API.

    Uses the livekit-plugins-openai package pointed at Ollama's
    local OpenAI-compatible endpoint.

    Args:
        settings: Application settings containing LLM model, temperature,
                  and Ollama base URL.
        **overrides: Runtime overrides. Supports 'model'.

    Returns:
        Configured OpenAI LLM plugin instance pointing to Ollama.
    """
    model = overrides.get("model", settings.llm.model)
    return openai.LLM(
        model=model,
        temperature=settings.llm.temperature,
        base_url=settings.keys.ollama_base_url,
        api_key="ollama",  # Ollama doesn't need a real key
    )


llm_registry.register("ollama", create, models=OLLAMA_MODELS)
