"""
Configuration endpoints — available providers, models, and default prompt.
"""

from __future__ import annotations

from fastapi import APIRouter
from loguru import logger

from agent.prompts.loader import load_prompt_from_file
from agent.providers.registry import llm_registry, stt_registry, tts_registry
from api.models.config import DefaultPromptResponse, ProviderInfo, ProvidersResponse
from config.settings import get_settings

router = APIRouter(prefix="/api/config", tags=["config"])


@router.get("/providers", response_model=ProvidersResponse)
async def get_providers() -> ProvidersResponse:
    """
    Return all available providers and their models.

    The frontend uses this to populate dropdown menus.

    Returns:
        ProvidersResponse with LLM, STT, TTS provider lists.
    """
    llm_providers = [
        ProviderInfo(name=name, models=llm_registry.get_models(name))
        for name in llm_registry.available()
    ]
    stt_providers = [
        ProviderInfo(name=name, models=stt_registry.get_models(name))
        for name in stt_registry.available()
    ]
    tts_providers = [
        ProviderInfo(name=name, models=tts_registry.get_models(name))
        for name in tts_registry.available()
    ]

    logger.debug(
        "Providers listed — LLM: {}, STT: {}, TTS: {}",
        len(llm_providers),
        len(stt_providers),
        len(tts_providers),
    )

    return ProvidersResponse(
        llm=llm_providers,
        stt=stt_providers,
        tts=tts_providers,
    )


@router.get("/default-prompt", response_model=DefaultPromptResponse)
async def get_default_prompt() -> DefaultPromptResponse:
    """
    Return the default system prompt.

    The frontend uses this to pre-fill the system prompt textarea.

    Returns:
        DefaultPromptResponse with the default prompt text.
    """
    settings = get_settings()
    prompt = load_prompt_from_file(settings)
    return DefaultPromptResponse(prompt=prompt)
