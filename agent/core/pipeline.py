"""
Pipeline builder — constructs an AgentSession from settings.

Creates the LiveKit AgentSession with the correct providers,
turn handling, and configuration. This is the bridge between
our provider registry and the LiveKit framework.
"""

from __future__ import annotations

from typing import Any, Optional, Tuple

from loguru import logger
from livekit.agents import AgentSession, TurnHandlingOptions

from agent.providers.registry import create_providers
from config.settings import Settings


class PipelineBuilder:
    """
    Builds a configured AgentSession from application settings.

    Usage:
        builder = PipelineBuilder(settings)
        session = builder.build()
        # or with runtime overrides:
        session = builder.build(
            llm_provider="openai",
            llm_model="gpt-4o",
            tts_voice="nova",
        )
    """

    def __init__(self, settings: Settings) -> None:
        """
        Initialize the pipeline builder.

        Args:
            settings: Application settings for provider and pipeline config.
        """
        self._settings = settings
        self._stt: Any = None
        self._llm: Any = None
        self._tts: Any = None
        self._vad: Any = None

    def build(
        self,
        llm_provider: Optional[str] = None,
        llm_model: Optional[str] = None,
        stt_provider: Optional[str] = None,
        tts_provider: Optional[str] = None,
        tts_voice: Optional[str] = None,
        tts_model: Optional[str] = None,
        language: Optional[str] = None,
    ) -> AgentSession:
        """
        Build and return a fully configured AgentSession.

        Creates providers from settings (with optional runtime overrides),
        and returns a session ready for `session.start()`.

        Args:
            llm_provider: Override LLM provider name.
            llm_model: Override LLM model name.
            stt_provider: Override STT provider name.
            tts_provider: Override TTS provider name.
            tts_voice: Override TTS voice name.
            tts_model: Override TTS model name.
            language: Override language code.

        Returns:
            Configured AgentSession instance.
        """
        stt, llm, tts, vad = create_providers(
            self._settings,
            llm_provider=llm_provider,
            llm_model=llm_model,
            stt_provider=stt_provider,
            tts_provider=tts_provider,
            tts_voice=tts_voice,
            tts_model=tts_model,
            language=language,
        )

        self._stt = stt
        self._llm = llm
        self._tts = tts
        self._vad = vad

        session = AgentSession(
            stt=stt,
            llm=llm,
            tts=tts,
            vad=vad,
            turn_handling=TurnHandlingOptions(
                endpointing={
                    "min_delay": 0.3,
                    "max_delay": 0.4,
                },
                interruption={
                    "mode": "vad",
                    "min_words": 3,
                    "resume_false_interruption": True,
                }
            )
        )

        logger.info(
            "Pipeline built — STT: {}, LLM: {}, TTS: {}, VAD: silero",
            stt_provider or self._settings.stt.provider,
            llm_provider or self._settings.llm.provider,
            tts_provider or self._settings.tts.provider,
        )

        return session

    @property
    def stt(self) -> Any:
        """Return the STT provider instance (available after build)."""
        return self._stt

    @property
    def llm(self) -> Any:
        """Return the LLM provider instance (available after build)."""
        return self._llm

    @property
    def tts(self) -> Any:
        """Return the TTS provider instance (available after build)."""
        return self._tts

    @property
    def vad(self) -> Any:
        """Return the VAD provider instance (available after build)."""
        return self._vad
