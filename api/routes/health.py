"""
Health check endpoint.
"""

from __future__ import annotations

from fastapi import APIRouter

from config.settings import get_settings

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
async def health_check() -> dict:
    """
    Health check endpoint.

    Returns:
        Health status with basic system info.
    """
    settings = get_settings()
    return {
        "status": "healthy",
        "service": "VoiceAI Agent",
        "version": "1.0.0",
        "defaults": {
            "llm_provider": settings.llm.provider,
            "stt_provider": settings.stt.provider,
            "tts_provider": settings.tts.provider,
        },
    }
