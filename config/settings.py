"""
Centralized settings module using pydantic-settings.

All configuration is loaded from environment variables / .env file.
Every tunable parameter lives here — no hardcoded values anywhere else.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class LiveKitConfig(BaseSettings):
    """LiveKit server connection settings."""

    model_config = SettingsConfigDict(env_prefix="LIVEKIT_", env_file=".env", extra="ignore")

    url: str = Field(default="ws://localhost:7880", description="LiveKit server WebSocket URL (internal, for agent)")
    public_url: Optional[str] = Field(default=None, description="LiveKit public WSS URL for browser clients (if self-hosted behind nginx)")
    api_key: str = Field(default="devkey", description="LiveKit API key")
    api_secret: str = Field(default="secret", description="LiveKit API secret")
    sip_trunk_id: Optional[str] = Field(default=None, description="SIP trunk ID for Phase 2")


class LLMConfig(BaseSettings):
    """LLM provider settings."""

    model_config = SettingsConfigDict(env_prefix="LLM_", env_file=".env", extra="ignore")

    provider: str = Field(default="openai", description="Default LLM provider name")
    model: str = Field(default="gpt-5.6-luna", description="Default model identifier")
    temperature: float = Field(default=0.7, description="Sampling temperature")
    max_tokens: int = Field(default=500, description="Maximum response tokens")


class STTConfig(BaseSettings):
    """Speech-to-Text provider settings."""

    model_config = SettingsConfigDict(env_prefix="STT_", env_file=".env", extra="ignore")

    provider: str = Field(default="sarvam", description="Default STT provider name")
    language: str = Field(default="unknown", description="Recognition language code")
    model: str = Field(default="saaras:v3", description="STT model identifier")


class TTSConfig(BaseSettings):
    """Text-to-Speech provider settings."""

    model_config = SettingsConfigDict(env_prefix="TTS_", env_file=".env", extra="ignore")

    provider: str = Field(default="sarvam", description="Default TTS provider name")
    voice: str = Field(default="pooja", description="Voice name or ID")
    speed: float = Field(default=0.9, description="Speech rate multiplier")
    model: str = Field(default="bulbul:v3", description="TTS model identifier")


class VADConfig(BaseSettings):
    """Voice Activity Detection settings."""

    model_config = SettingsConfigDict(env_prefix="VAD_", env_file=".env", extra="ignore")

    provider: str = Field(default="silero", description="VAD provider (always silero)")
    sensitivity: float = Field(default=0.5, description="VAD sensitivity threshold")


class AgentConfig(BaseSettings):
    """Agent personality and behavior settings."""

    model_config = SettingsConfigDict(env_prefix="", env_file=".env", extra="ignore")

    agent_name: str = Field(default="VoiceAI", description="Agent display name")
    agent_language: str = Field(default="en-IN", description="Agent spoken language")
    system_prompt_file: str = Field(
        default="agent/prompts/default.txt",
        description="Path to the default system prompt file",
    )
    max_session_duration: int = Field(default=600, description="Max session length in seconds")
    silence_timeout: int = Field(default=10, description="Silence timeout before re-prompting")
    silence_prompt_message: str = Field(
        default="The user has been silent for a while. Gently ask if they're still there or if they need any help. Keep it brief and natural.",
        description="Prompt to send to LLM when the user is silent"
    )
    enable_interruptions: bool = Field(default=True, description="Allow user to interrupt agent")
    
    # Auto-hangup and silence disconnect
    goodbye_grace_seconds: float = Field(
        default=3.0,
        description="Seconds to wait after goodbye before disconnecting"
    )
    goodbye_phrases: str = Field(
        default="goodbye,bye,good bye,alvida,dhanyavaad,thank you goodbye,have a good day,take care",
        description="Comma-separated goodbye trigger phrases (case-insensitive)"
    )
    silence_disconnect_timeout: int = Field(
        default=50,
        description="Seconds of total silence before disconnecting the call entirely"
    )


class APIConfig(BaseSettings):
    """REST API server settings."""

    model_config = SettingsConfigDict(env_prefix="API_", env_file=".env", extra="ignore")

    host: str = Field(default="0.0.0.0", description="API bind host")
    port: int = Field(default=7218, description="API bind port")


class SIPConfig(BaseSettings):
    """SIP / Exotel settings for outbound calling."""

    model_config = SettingsConfigDict(env_prefix="", env_file=".env", extra="ignore")

    sip_enabled: bool = Field(default=False, description="Enable SIP trunking")
    exotel_sip_host: Optional[str] = Field(default=None, description="Exotel SIP hostname")
    exotel_sip_username: Optional[str] = Field(default=None, description="Exotel SIP trunk ID / username")
    exotel_sip_password: Optional[str] = Field(default=None, description="Exotel SIP password")
    exotel_did_number: Optional[str] = Field(default=None, description="Exotel DID phone number (caller ID)")
    sip_outbound_trunk_id: Optional[str] = Field(default=None, description="LiveKit outbound SIP trunk ID")


class DatabaseConfig(BaseSettings):
    """PostgreSQL database settings."""

    model_config = SettingsConfigDict(env_prefix="DATABASE_", env_file=".env", extra="ignore")

    host: Optional[str] = Field(default=None, description="PostgreSQL host")
    port: int = Field(default=5432, description="PostgreSQL port")
    name: str = Field(default="voiceai", description="Database name")
    user: str = Field(default="postgres", description="Database user")
    password: str = Field(default="", description="Database password")
    ssl_mode: Optional[str] = Field(default="require", description="SSL mode (require for cloud)")


class DemoConfig(BaseSettings):
    """Demo page authentication settings."""

    model_config = SettingsConfigDict(env_prefix="DEMO_", env_file=".env", extra="ignore")

    token_secret: str = Field(default="", description="Secret for signing demo JWT tokens")
    base_url: str = Field(
        default="https://ai1.strategicerpcloud.com/voiceai",
        description="Base URL for demo link generation",
    )
    token_expiry_minutes: int = Field(default=30, description="Demo token expiry in minutes")

class PricingConfig(BaseSettings):
    """Cost conversion and pricing configurations."""
    model_config = SettingsConfigDict(env_prefix="PRICING_", env_file=".env", extra="ignore")
    usd_to_inr_rate: float = Field(default=83.5, description="Conversion rate from USD to INR")
    dashboard_username: str = Field(default="admin", description="Username for dashboard access")
    dashboard_password: str = Field(default="strategic2026", description="Password for dashboard access")



class WebhookConfig(BaseSettings):
    """Webhook delivery settings."""

    model_config = SettingsConfigDict(env_prefix="WEBHOOK_", env_file=".env", extra="ignore")

    secret: str = Field(default="change_this_to_random_string", description="HMAC signing secret")
    max_retries: int = Field(default=3, description="Maximum delivery retries")
    timeout_seconds: int = Field(default=10, description="HTTP request timeout")


class LogConfig(BaseSettings):
    """Logging settings."""

    model_config = SettingsConfigDict(env_prefix="LOG_", env_file=".env", extra="ignore")

    level: str = Field(default="INFO", description="Log level")
    format: str = Field(default="json", description="Log output format: json or text")


class ProviderKeysConfig(BaseSettings):
    """API keys for all providers. Each provider reads its own key."""

    model_config = SettingsConfigDict(env_prefix="")

    # Sarvam AI (primary)
    sarvam_api_key: Optional[str] = Field(default=None, description="Sarvam AI API key")
    sarvam_api_base_url: str = Field(
        default="https://api.sarvam.ai",
        description="Sarvam AI API base URL",
    )

    # OpenAI
    openai_api_key: Optional[str] = Field(default=None, description="OpenAI API key")
    openai_base_url: Optional[str] = Field(default=None, description="OpenAI Base URL (for OpenRouter, etc.)")

    # Other LLM providers
    anthropic_api_key: Optional[str] = Field(default=None, description="Anthropic API key")
    groq_api_key: Optional[str] = Field(default=None, description="Groq API key")
    gemini_api_key: Optional[str] = Field(default=None, alias="GEMINI_API_KEY", description="Google Gemini API key")

    # STT providers
    deepgram_api_key: Optional[str] = Field(default=None, description="Deepgram API key")
    assemblyai_api_key: Optional[str] = Field(default=None, description="AssemblyAI API key")
    azure_speech_key: Optional[str] = Field(default=None, description="Azure Speech key")
    azure_speech_region: Optional[str] = Field(default=None, description="Azure Speech region")

    # TTS providers
    elevenlabs_api_key: Optional[str] = Field(default=None, description="ElevenLabs API key")
    cartesia_api_key: Optional[str] = Field(default=None, description="Cartesia API key")

    # Ollama
    ollama_base_url: str = Field(
        default="http://localhost:11434/v1",
        description="Ollama OpenAI-compat API base URL",
    )


class Settings(BaseSettings):
    """
    Root settings aggregator.

    Loads all configuration from a single .env file.
    Sub-configs are composed as nested models.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    livekit: LiveKitConfig = Field(default_factory=LiveKitConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    stt: STTConfig = Field(default_factory=STTConfig)
    tts: TTSConfig = Field(default_factory=TTSConfig)
    vad: VADConfig = Field(default_factory=VADConfig)
    agent: AgentConfig = Field(default_factory=AgentConfig)
    api: APIConfig = Field(default_factory=APIConfig)
    sip: SIPConfig = Field(default_factory=SIPConfig)
    database: DatabaseConfig = Field(default_factory=DatabaseConfig)
    demo: DemoConfig = Field(default_factory=DemoConfig)
    pricing: PricingConfig = Field(default_factory=PricingConfig)
    webhook: WebhookConfig = Field(default_factory=WebhookConfig)
    log: LogConfig = Field(default_factory=LogConfig)
    keys: ProviderKeysConfig = Field(default_factory=ProviderKeysConfig)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """
    Return a cached singleton of application settings.

    Settings are loaded once from .env and environment variables,
    then cached for the lifetime of the process.
    """
    return Settings()
