"""
Pydantic request/response models for session endpoints.
"""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator


class SessionStartRequest(BaseModel):
    """Request body for POST /api/session/start."""

    llm_provider: str = Field(default="sarvam", description="LLM provider name")
    llm_model: str = Field(default="sarvam-30b", description="LLM model name")
    stt_provider: str = Field(default="deepgram", description="STT provider name")
    tts_provider: str = Field(default="sarvam", description="TTS provider name")
    tts_voice: str = Field(default="shreya", description="TTS voice name")
    language: str = Field(default="en-IN", description="Language code")
    system_prompt: str = Field(description="System prompt for the agent")
    webhook_url: Optional[str] = Field(default=None, description="Webhook URL for post-session delivery")
    demo_token: Optional[str] = Field(default=None, description="Optional JWT token from demo link to pass agent_id and webhook_url")
    agent_id: Optional[str] = Field(default=None, description="Agent ID (typically decoded from demo_token)")

    @field_validator("system_prompt")
    @classmethod
    def validate_system_prompt(cls, v: str) -> str:
        """Validate system prompt is not empty, not blank, correct length."""
        if not v:
            raise ValueError("System prompt is required")
        if not v.strip():
            raise ValueError("System prompt cannot be blank")
        if len(v.strip()) < 10:
            raise ValueError("System prompt too short (minimum 10 characters)")
        if len(v) > 10000:
            raise ValueError("System prompt too long (maximum 10000 characters)")
        return v


class SessionStartResponse(BaseModel):
    """Response body for POST /api/session/start."""

    session_id: str = Field(description="Unique session identifier")
    livekit_url: str = Field(description="LiveKit server WebSocket URL")
    livekit_token: str = Field(description="JWT token for browser to connect")
    room_name: str = Field(description="LiveKit room name")
    status: str = Field(default="created", description="Session status")


class TranscriptEntryResponse(BaseModel):
    """Single transcript entry in responses."""

    speaker: str
    text: str
    timestamp: str


class SessionEndResponse(BaseModel):
    """Response body for POST /api/session/{session_id}/end."""

    session_id: str
    duration_seconds: float
    transcript: List[TranscriptEntryResponse]
    summary: Optional[str] = None
    sentiment: Optional[str] = None
    webhook_status: Literal["delivered", "failed", "skipped"] = "skipped"


class SessionStatusResponse(BaseModel):
    """Response body for GET /api/session/{session_id}/status."""

    session_id: str
    status: str
    duration_seconds: float
    turn_count: int
    llm_provider: str
    stt_provider: str
    tts_provider: str


class SessionTranscriptResponse(BaseModel):
    """Response body for GET /api/session/{session_id}/transcript."""

    session_id: str
    transcript: List[TranscriptEntryResponse]
    turn_count: int
