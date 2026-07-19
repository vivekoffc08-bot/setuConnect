from __future__ import annotations

import re
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class OutboundCallRequest(BaseModel):
    """Request body for POST /api/call/outbound."""

    phone_number: str = Field(description="Destination phone number in E.164 format (e.g., +1234567890)")
    system_prompt: Optional[str] = Field(default=None, description="Optional override for system prompt")
    
    # Optional provider overrides
    llm_provider: Optional[str] = Field(default=None)
    llm_model: Optional[str] = Field(default=None)
    stt_provider: Optional[str] = Field(default=None)
    tts_provider: Optional[str] = Field(default=None)
    tts_voice: Optional[str] = Field(default=None)
    language: Optional[str] = Field(default=None)
    webhook_url: Optional[str] = Field(default=None, description="Optional webhook URL for post-call summary delivery")

    @field_validator("phone_number")
    @classmethod
    def validate_phone_number(cls, v: str) -> str:
        """Validate phone number is in E.164 format or standard numeric string."""
        # Simple validation: allow leading +, followed by 7 to 15 digits
        cleaned = re.sub(r'[\s\-\(\)]', '', v)
        if not re.match(r'^\+?[1-9]\d{6,14}$', cleaned):
            raise ValueError("Invalid phone number format. Use E.164 (e.g., +1234567890)")
        # Ensure it has a + prefix for SIP
        if not cleaned.startswith('+'):
            cleaned = '+' + cleaned
        return cleaned

    @field_validator("system_prompt")
    @classmethod
    def validate_system_prompt(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            if not v.strip():
                raise ValueError("System prompt cannot be blank")
            if len(v) > 10000:
                raise ValueError("System prompt too long (maximum 10000 characters)")
        return v


class OutboundCallResponse(BaseModel):
    """Response body for POST /api/call/outbound."""

    call_id: str
    session_id: str
    room_name: str
    phone_number: str
    status: str

class CallTriggerRequest(BaseModel):
    """Simplified request body for POST /api/calls."""

    number: str = Field(description="Destination phone number in E.164 format")
    prompt: Optional[str] = Field(default=None, description="System prompt to use for the call")
    agent_id: Optional[str] = Field(default="default", description="ID of the voice agent")
    webhook_url: Optional[str] = Field(default=None, description="Webhook URL for post-call delivery")

    @field_validator("number")
    @classmethod
    def validate_number(cls, v: str) -> str:
        # Re-use phone number validation
        cleaned = re.sub(r'[\s\-\(\)]', '', v)
        if not re.match(r'^\+?[1-9]\d{6,14}$', cleaned):
            raise ValueError("Invalid phone number format. Use E.164 (e.g., +1234567890)")
        if not cleaned.startswith('+'):
            cleaned = '+' + cleaned
        return cleaned

class CallTriggerResponse(BaseModel):
    """Response body for POST /api/calls."""

    call_id: str = Field(description="Unique identifier for the call")
    session_id: str = Field(description="Unique identifier for the session (same as call_id)")
    phone_number: str = Field(description="Destination phone number")
    agent_id: str = Field(description="Agent identifier")
    system_prompt: str = Field(description="System prompt used")
    status: str = Field(default="dialing", description="Initial status of the call")
