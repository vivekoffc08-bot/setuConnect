"""
Session manager — per-session state tracking.

Maintains conversation transcript, timing, and metadata
for each active voice session. This is the same session
manager used in both Phase 1 (local) and Phase 2 (SIP calls).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Dict, List, Literal, Optional

from loguru import logger
from pydantic import BaseModel, Field


class TranscriptEntry(BaseModel):
    """A single entry in the conversation transcript."""

    speaker: Literal["agent", "user"] = Field(description="Who spoke")
    text: str = Field(description="What was said")
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(),
        description="ISO8601 timestamp of the utterance",
    )


class SessionState(BaseModel):
    """Complete state for a single voice session."""

    session_id: str = Field(
        default_factory=lambda: str(uuid.uuid4()),
        description="Unique session identifier",
    )
    started_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(),
        description="Session start time (ISO8601)",
    )
    ended_at: Optional[str] = Field(default=None, description="Session end time")
    transcript: List[TranscriptEntry] = Field(
        default_factory=list,
        description="Ordered conversation transcript",
    )
    concise_transcript: List[str] = Field(default_factory=list, description="Formatted transcript array")
    turn_count: int = Field(default=0, description="Number of completed turns")
    status: Literal["dialing", "in_progress", "completed", "failed", "no_answer", "error"] = Field(
        default="in_progress",
        description="Current session status",
    )
    # Provider config for this session
    llm_provider: str = Field(default="openai", description="LLM provider used")
    llm_model: str = Field(default="gpt-5.6-luna", description="LLM model used")
    stt_provider: str = Field(default="sarvam", description="STT provider used")
    tts_provider: str = Field(default="sarvam", description="TTS provider used")
    tts_voice: str = Field(default="rohan", description="TTS voice used")
    language: str = Field(default="en-IN", description="Language code")
    system_prompt: str = Field(default="", description="System prompt used for this session")
    webhook_url: Optional[str] = Field(default=None, description="Webhook URL for delivery")
    # Post-session data
    summary: Optional[str] = None
    sentiment: Optional[str] = None
    recording_path: Optional[str] = None
    
    # Cost tracking
    llm_input_tokens: int = 0
    llm_cached_tokens: int = 0
    llm_output_tokens: int = 0
    stt_billed_seconds: float = 0.0
    tts_billed_characters: int = 0
    
    metadata: Dict = Field(
        default_factory=dict,
        description="Arbitrary metadata (room_name, call_id, etc.)",
    )


class SessionManager:
    """
    Manages session state synchronously across the LiveKit thread.

    Provides a clean interface for state mutation while keeping
    data cleanly separated from the LiveKit agent logic.
    """

    def __init__(
        self,
        session_id: Optional[str] = None,
        llm_provider: str = "openai",
        llm_model: str = "gpt-5.6-luna",
        stt_provider: str = "sarvam",
        tts_provider: str = "sarvam",
        tts_voice: str = "rohan",
        language: str = "unknown",
        system_prompt: str = "",
        webhook_url: Optional[str] = None,
        metadata: Optional[Dict] = None,
    ) -> None:
        """
        Initialize a new session.

        Args:
            session_id: Optional pre-assigned session ID.
            llm_provider: LLM provider name.
            llm_model: LLM model name.
            stt_provider: STT provider name.
            tts_provider: TTS provider name.
            tts_voice: TTS voice name.
            language: Language code.
            system_prompt: The system prompt for this session.
            webhook_url: Optional webhook URL for post-session delivery.
            metadata: Optional metadata to attach to the session.
        """
        state_kwargs: Dict = {
            "llm_provider": llm_provider,
            "llm_model": llm_model,
            "stt_provider": stt_provider,
            "tts_provider": tts_provider,
            "tts_voice": tts_voice,
            "language": language,
            "system_prompt": system_prompt,
            "webhook_url": webhook_url,
            "metadata": metadata or {},
        }
        if session_id:
            state_kwargs["session_id"] = session_id

        self._state = SessionState(**state_kwargs)
        logger.info(
            "Session created: {} (LLM={}, STT={}, TTS={})",
            self._state.session_id,
            llm_provider,
            stt_provider,
            tts_provider,
        )

    @property
    def session_id(self) -> str:
        """Return the session's unique ID."""
        return self._state.session_id

    @property
    def state(self) -> SessionState:
        """Return the current session state."""
        return self._state

    @property
    def transcript(self) -> List[TranscriptEntry]:
        """Return the conversation transcript."""
        return self._state.transcript

    @property
    def duration_seconds(self) -> float:
        """Calculate session duration in seconds."""
        start = datetime.fromisoformat(self._state.started_at)
        end = (
            datetime.fromisoformat(self._state.ended_at)
            if self._state.ended_at
            else datetime.now(timezone.utc)
        )
        return (end - start).total_seconds()

    def add_user_speech(self, text: str) -> None:
        """
        Record a user utterance in the transcript.

        Args:
            text: The transcribed user speech.
        """
        entry = TranscriptEntry(speaker="user", text=text)
        self._state.transcript.append(entry)
        self._state.turn_count += 1
        
        self._state.concise_transcript.append(f"User: {text}")
        
        logger.debug(
            "User said: {} (session={})",
            text[:100],
            self._state.session_id,
        )

    def add_agent_speech(self, text: str) -> None:
        """
        Record an agent utterance in the transcript.

        Args:
            text: The agent speech.
        """
        entry = TranscriptEntry(speaker="agent", text=text)
        self._state.transcript.append(entry)
        self._state.turn_count += 1
        
        self._state.concise_transcript.append(f"Agent: {text}")
        
        logger.debug(
            "Agent said: {} (session={})",
            text[:100],
            self._state.session_id,
        )

    def add_llm_metrics(
        self,
        input_tokens: int = 0,
        cached_tokens: int = 0,
        output_tokens: int = 0,
    ) -> None:
        """Accumulate LLM token usage from metrics_collected events."""
        self._state.llm_input_tokens += input_tokens
        self._state.llm_cached_tokens += cached_tokens
        self._state.llm_output_tokens += output_tokens

    def add_stt_metrics(self, duration: float = 0.0) -> None:
        """Accumulate STT audio duration from metrics_collected events."""
        self._state.stt_billed_seconds += duration

    def add_tts_metrics(self, characters: int = 0) -> None:
        """Accumulate TTS character count from metrics_collected events."""
        self._state.tts_billed_characters += characters

    def set_summary(self, summary: str, sentiment: str = "neutral") -> None:
        """
        Set the post-session summary and sentiment.

        Args:
            summary: AI-generated conversation summary.
            sentiment: Detected sentiment (positive/neutral/negative).
        """
        self._state.summary = summary
        self._state.sentiment = sentiment

    def end_session(
        self, status: Literal["completed", "failed", "timeout"] = "completed"
    ) -> SessionState:
        """
        End the session and return final state.

        Args:
            status: How the session ended.

        Returns:
            The final session state with end time set.
        """
        self._state.ended_at = datetime.now(timezone.utc).isoformat()
        self._state.status = status
        logger.info(
            "Session ended: {} — status={}, duration={:.1f}s, turns={}",
            self._state.session_id,
            status,
            self.duration_seconds,
            self._state.turn_count,
        )
        return self._state

    def to_dict(self) -> Dict:
        """Serialize session state to a dictionary."""
        return self._state.model_dump()
