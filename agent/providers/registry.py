"""
Provider Registry — factory pattern for pluggable AI providers.

Architecture:
    Each provider module (e.g., agent/providers/llm/openai_llm.py) registers
    a factory function with the appropriate registry. At runtime, the
    registry creates the correct LiveKit plugin instance based on the
    provider name in settings or runtime configuration.

Adding a new provider:
    1. Create a new file in the appropriate providers/ subdirectory.
    2. Define a `create(settings: Settings, **overrides) -> PluginInstance` function.
    3. Call `<type>_registry.register("name", create)` at module level.
    4. Import the module in _import_all_providers().
    That's it. Nothing else changes.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, Optional, Tuple

from loguru import logger

from config.settings import Settings


class ProviderRegistry:
    """
    Generic registry that maps provider names to factory functions.

    Each factory function takes a Settings instance and optional overrides,
    returning a configured LiveKit plugin object (STT, LLM, TTS, or VAD).
    """

    def __init__(self, provider_type: str) -> None:
        """
        Initialize a registry for a specific provider type.

        Args:
            provider_type: Human-readable type name (e.g., "LLM", "STT").
        """
        self._provider_type = provider_type
        self._factories: Dict[str, Callable[..., Any]] = {}
        self._models: Dict[str, list[str]] = {}

    def register(
        self,
        name: str,
        factory: Callable[..., Any],
        models: Optional[list[str]] = None,
    ) -> None:
        """
        Register a factory function under a given name.

        Args:
            name: Provider identifier (e.g., "openai", "deepgram").
            factory: Callable that accepts Settings + overrides and returns a plugin instance.
            models: Optional list of available model names for this provider.
        """
        if name in self._factories:
            logger.warning(
                "Overwriting existing {} provider: {}",
                self._provider_type,
                name,
            )
        self._factories[name] = factory
        if models:
            self._models[name] = models
        logger.debug("Registered {} provider: {}", self._provider_type, name)

    def create(self, name: str, settings: Settings, **overrides: Any) -> Any:
        """
        Create a provider instance by name.

        Args:
            name: Provider identifier to look up.
            settings: Application settings for configuration.
            **overrides: Runtime overrides (e.g., model, voice).

        Returns:
            Configured plugin instance.

        Raises:
            ValueError: If the provider name is not registered.
        """
        if name not in self._factories:
            available = ", ".join(sorted(self._factories.keys()))
            raise ValueError(
                f"Unknown {self._provider_type} provider: '{name}'. "
                f"Available: [{available}]"
            )
        logger.info("Creating {} provider: {}", self._provider_type, name)
        return self._factories[name](settings, **overrides)

    def available(self) -> list[str]:
        """Return sorted list of registered provider names."""
        return sorted(self._factories.keys())

    def get_models(self, name: str) -> list[str]:
        """
        Return available models for a provider.

        Args:
            name: Provider identifier.

        Returns:
            List of model names, empty if not registered.
        """
        return self._models.get(name, [])

    def all_providers_with_models(self) -> Dict[str, list[str]]:
        """Return dict of all providers mapped to their available models."""
        return {name: self._models.get(name, []) for name in sorted(self._factories.keys())}

    def __contains__(self, name: str) -> bool:
        """Check if a provider name is registered."""
        return name in self._factories


# ---------------------------------------------------------------------------
# Global registry instances — one per provider type
# ---------------------------------------------------------------------------

llm_registry = ProviderRegistry("LLM")
stt_registry = ProviderRegistry("STT")
tts_registry = ProviderRegistry("TTS")
vad_registry = ProviderRegistry("VAD")


def _import_all_providers() -> None:
    """
    Import all provider modules to trigger their self-registration.

    Each provider module calls `<type>_registry.register(...)` at import time.
    Wrapped in try/except to gracefully ignore uninstalled providers.
    """
    # LLM providers
    try:
        import agent.providers.llm.sarvam_llm  # noqa: F401
    except ImportError:
        pass
    try:
        import agent.providers.llm.openai_llm  # noqa: F401
    except ImportError:
        pass
    try:
        import agent.providers.llm.anthropic  # noqa: F401
    except ImportError:
        pass
    try:
        import agent.providers.llm.groq  # noqa: F401
    except ImportError:
        pass
    try:
        import agent.providers.llm.gemini  # noqa: F401
    except ImportError:
        pass
    try:
        import agent.providers.llm.ollama  # noqa: F401
    except ImportError:
        pass

    # STT providers
    try:
        import agent.providers.stt.sarvam  # noqa: F401
    except ImportError:
        pass
    try:
        import agent.providers.stt.deepgram  # noqa: F401
    except ImportError:
        pass
    try:
        import agent.providers.stt.assemblyai  # noqa: F401
    except ImportError:
        pass
    try:
        import agent.providers.stt.google  # noqa: F401
    except ImportError:
        pass
    try:
        import agent.providers.stt.whisper  # noqa: F401
    except ImportError:
        pass
    try:
        import agent.providers.stt.azure  # noqa: F401
    except ImportError:
        pass

    # TTS providers
    try:
        import agent.providers.tts.sarvam  # noqa: F401
    except ImportError:
        pass
    try:
        import agent.providers.tts.elevenlabs  # noqa: F401
    except ImportError:
        pass
    try:
        import agent.providers.tts.openai_tts  # noqa: F401
    except ImportError:
        pass
    try:
        import agent.providers.tts.cartesia  # noqa: F401
    except ImportError:
        pass
    try:
        import agent.providers.tts.azure  # noqa: F401
    except ImportError:
        pass
    try:
        import agent.providers.tts.google  # noqa: F401
    except ImportError:
        pass

    # VAD providers
    try:
        import agent.providers.vad.silero  # noqa: F401
    except ImportError:
        pass


# Call it immediately at module scope
_import_all_providers()


def create_providers(
    settings: Settings,
    llm_provider: Optional[str] = None,
    llm_model: Optional[str] = None,
    stt_provider: Optional[str] = None,
    tts_provider: Optional[str] = None,
    tts_voice: Optional[str] = None,
    tts_model: Optional[str] = None,
    language: Optional[str] = None,
) -> Tuple[Any, Any, Any, Any]:
    """
    Create all four provider instances from settings with optional overrides.

    Args:
        settings: Application settings with provider names and config.
        llm_provider: Override LLM provider name.
        llm_model: Override LLM model name.
        stt_provider: Override STT provider name.
        tts_provider: Override TTS provider name.
        tts_voice: Override TTS voice name.
        tts_model: Override TTS model name.
        language: Override language code.

    Returns:
        Tuple of (stt, llm, tts, vad) ready for AgentSession.
    """
    _stt_provider = stt_provider or settings.stt.provider
    _llm_provider = llm_provider or settings.llm.provider
    _tts_provider = tts_provider or settings.tts.provider
    _vad_provider = settings.vad.provider  # VAD is always silero

    stt = stt_registry.create(
        _stt_provider,
        settings,
        language=language or settings.stt.language,
    )
    llm = llm_registry.create(
        _llm_provider,
        settings,
        model=llm_model or settings.llm.model,
    )
    tts = tts_registry.create(
        _tts_provider,
        settings,
        voice=tts_voice or settings.tts.voice,
        model=tts_model or settings.tts.model,
    )
    vad = vad_registry.create(_vad_provider, settings)

    logger.info(
        "Providers created — STT: {}, LLM: {} ({}), TTS: {} (voice={}), VAD: {}",
        _stt_provider,
        _llm_provider,
        llm_model or settings.llm.model,
        _tts_provider,
        tts_voice or settings.tts.voice,
        _vad_provider,
    )

    return stt, llm, tts, vad
