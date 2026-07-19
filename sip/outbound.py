"""
Outbound calling logic.

Uses the LiveKit SIP API to dial phone numbers through the
Exotel SIP trunk and connect them to an AI agent session.
"""

from __future__ import annotations

import json
import re
import uuid

from livekit import api as lkapi
from loguru import logger

from config.settings import Settings


def _normalize_indian_number(phone: str) -> str:
    """Normalize an Indian phone number to 0XXXXXXXXXX format.

    Exotel updated the trunk to expect the 0 prefix instead of +91.
    """
    digits = re.sub(r"[^\d+]", "", phone.strip())

    if digits.startswith("+91"):
        return f"0{digits[3:]}"
    if digits.startswith("91") and len(digits) == 12:
        return f"0{digits[2:]}"
    if len(digits) == 10:
        return f"0{digits}"
    # If it's already 0 prefixed or an international format, return as is
    return digits


class OutboundDialer:
    """Handles initiating outbound SIP calls via LiveKit."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def dial(
        self,
        phone_number: str,
        system_prompt: str,
        *,
        llm_provider: str | None = None,
        llm_model: str | None = None,
        stt_provider: str | None = None,
        tts_provider: str | None = None,
        tts_voice: str | None = None,
        language: str | None = None,
        agent_id: str = "default",
        session_id_override: str | None = None,
        webhook_url: str | None = None,
    ) -> dict:
        """
        Initiate an outbound call to a phone number.

        Creates a LiveKit room, dispatches the AI agent into it,
        then dials the phone number via SIP to connect the caller
        to the agent.

        Args:
            phone_number: Destination number (E.164 format).
            system_prompt: System prompt for the agent session.
            llm_provider: Optional LLM provider override.
            llm_model: Optional LLM model override.
            stt_provider: Optional STT provider override.
            tts_provider: Optional TTS provider override.
            tts_voice: Optional TTS voice override.
            language: Optional language override.
            agent_id: The ID of the agent connecting to this call.
            session_id_override: Optional ID to force as the session_id (and call_id).
            webhook_url: Optional Webhook URL.

        Returns:
            Dict with call_id, session_id, room_name, and status.

        Raises:
            ValueError: If SIP is not configured.
            RuntimeError: If the SIP call fails.
        """
        sip_cfg = self.settings.sip
        if not sip_cfg.sip_enabled:
            raise ValueError("SIP is not enabled. Set SIP_ENABLED=true in .env")
        if not sip_cfg.sip_outbound_trunk_id:
            raise ValueError(
                "SIP_OUTBOUND_TRUNK_ID is not set. "
                "Run 'python3 sip/setup_trunk.py' first."
            )

        # Normalize phone number to +91 format (Exotel requirement)
        phone_number = _normalize_indian_number(phone_number)
        logger.info("Normalized phone number to: {}", phone_number)

        # If override is provided, use it for both call_id and session_id
        if session_id_override:
            call_id = session_id_override
            session_id = session_id_override
        else:
            call_id = str(uuid.uuid4())
            session_id = str(uuid.uuid4())
            
        room_name = f"sip-call-{call_id[:12]}"

        # Build metadata for the agent worker
        metadata = json.dumps({
            "session_id": session_id,
            "call_id": call_id,
            "call_type": "outbound",
            "phone_number": phone_number,
            "agent_id": agent_id,
            "llm_provider": llm_provider or self.settings.llm.provider,
            "llm_model": llm_model or self.settings.llm.model,
            "stt_provider": stt_provider or self.settings.stt.provider,
            "tts_provider": tts_provider or self.settings.tts.provider,
            "tts_voice": tts_voice or self.settings.tts.voice,
            "language": language or self.settings.stt.language,
            "system_prompt": system_prompt,
            "webhook_url": webhook_url,
        })

        lk = lkapi.LiveKitAPI(
            self.settings.livekit.url,
            self.settings.livekit.api_key,
            self.settings.livekit.api_secret,
        )

        try:
            # Step 1: Create the room with agent dispatch
            logger.info(
                "Creating room {} for outbound call to {}",
                room_name, phone_number,
            )
            await lk.room.create_room(
                lkapi.CreateRoomRequest(
                    name=room_name,
                    empty_timeout=30,
                    max_participants=2,
                )
            )

            # Step 2: Explicitly dispatch the agent into the room
            # Using the AgentDispatch API (server-side) instead of embedding
            # dispatch config in a JWT token, which only works when a client
            # actually joins with that token.
            logger.info(
                "Dispatching voice-agent into room {}",
                room_name,
            )
            await lk.agent_dispatch.create_dispatch(
                lkapi.CreateAgentDispatchRequest(
                    agent_name="voice-agent",
                    room=room_name,
                    metadata=metadata,
                )
            )

            # Step 4: Create the SIP participant (dial the phone number)
            logger.info(
                "Dialing {} via SIP trunk {}",
                phone_number, sip_cfg.sip_outbound_trunk_id,
            )

            sip_participant = await lk.sip.create_sip_participant(
                lkapi.CreateSIPParticipantRequest(
                    sip_trunk_id=sip_cfg.sip_outbound_trunk_id,
                    sip_call_to=phone_number,
                    room_name=room_name,
                    participant_identity=f"sip-{phone_number}",
                    participant_name=f"Phone {phone_number}",
                    participant_metadata=metadata,
                )
            )

            logger.info(
                "Outbound call initiated — call_id={}, room={}, sip_participant={}",
                call_id, room_name,
                getattr(sip_participant, "participant_identity", "unknown"),
            )

            return {
                "call_id": call_id,
                "session_id": session_id,
                "room_name": room_name,
                "phone_number": phone_number,
                "status": "dialing",
            }

        except Exception as exc:
            logger.error("Outbound call failed: {}", exc)
            # Clean up the room on failure
            try:
                await lk.room.delete_room(
                    lkapi.DeleteRoomRequest(room=room_name)
                )
            except Exception:
                pass
            raise RuntimeError(f"Outbound call failed: {exc}") from exc
        finally:
            await lk.aclose()
