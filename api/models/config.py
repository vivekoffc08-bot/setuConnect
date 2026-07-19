"""
Pydantic models for configuration endpoints.
"""

from __future__ import annotations

from typing import Dict, List

from pydantic import BaseModel, Field


class ProviderInfo(BaseModel):
    """Information about a single provider."""

    name: str = Field(description="Provider identifier")
    models: List[str] = Field(default_factory=list, description="Available models")


class ProvidersResponse(BaseModel):
    """Response body for GET /api/config/providers."""

    llm: List[ProviderInfo] = Field(description="Available LLM providers")
    stt: List[ProviderInfo] = Field(description="Available STT providers")
    tts: List[ProviderInfo] = Field(description="Available TTS providers")


class DefaultPromptResponse(BaseModel):
    """Response body for GET /api/config/default-prompt."""

    prompt: str = Field(description="Default system prompt text")
