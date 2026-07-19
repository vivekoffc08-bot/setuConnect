"""
Session endpoints — start, end, status, transcript.

Handles session lifecycle:
- POST /api/session/start — create room, generate token, dispatch agent
- POST /api/session/{id}/end — end session, trigger post-processing
- GET /api/session/{id}/status — current session state
- GET /api/session/{id}/transcript — conversation transcript
"""

from __future__ import annotations

import json
import uuid

from fastapi import APIRouter, HTTPException
from livekit import api as lkapi
from loguru import logger

from agent.core.agent import SESSION_STORE
from agent.services.summary import SummaryService
from agent.services.webhook import WebhookService
from agent.services.cost import calculate_call_cost
from db.repository import CallRepository
from api.models.session import (
    SessionEndResponse,
    SessionStartRequest,
    SessionStartResponse,
    SessionStatusResponse,
    SessionTranscriptResponse,
    TranscriptEntryResponse,
)
from config.settings import get_settings

router = APIRouter(prefix="/api/session", tags=["session"])

# In-memory store for session metadata (room_name → session_id mapping)
_room_sessions: dict[str, str] = {}


@router.post("/start", response_model=SessionStartResponse)
async def start_session(request: SessionStartRequest) -> SessionStartResponse:
    """
    Start a new voice agent session.

    Creates a LiveKit room, generates a JWT token for the browser client,
    and dispatches the agent with the session configuration as metadata.

    Args:
        request: Session configuration including providers and system prompt.

    Returns:
        SessionStartResponse with room name, token, and session ID.
    """
    settings = get_settings()
    session_id = str(uuid.uuid4())
    room_name = f"session-{session_id}"

    logger.info(
        "Starting session {} — LLM={}, STT={}, TTS={}",
        session_id,
        request.llm_provider,
        request.stt_provider,
        request.tts_provider,
    )

    # Build metadata for the agent worker
    
    agent_id = request.agent_id or "default"
    webhook_url = request.webhook_url
    
    if request.demo_token:
        try:
            import jwt
            payload = jwt.decode(request.demo_token, settings.demo.token_secret, algorithms=["HS256"])
            agent_id = payload.get("agent_id", agent_id)
            webhook_url = payload.get("webhook_url", webhook_url)
        except Exception as exc:
            logger.warning("Failed to decode demo_token in session start: {}", exc)

    metadata = json.dumps({
        "session_id": session_id,
        "agent_id": agent_id,
        "llm_provider": request.llm_provider,
        "llm_model": request.llm_model,
        "stt_provider": request.stt_provider,
        "tts_provider": request.tts_provider,
        "tts_voice": request.tts_voice,
        "language": request.language,
        "system_prompt": request.system_prompt,
        "webhook_url": webhook_url,
    })

    # Determine LiveKit URL for browser client
    # Use public_url (wss:// via nginx) if set, otherwise fall back to internal url
    livekit_url = settings.livekit.public_url or settings.livekit.url

    # Generate access token for the browser client with agent dispatch
    try:
        token = (
            lkapi.AccessToken(settings.livekit.api_key, settings.livekit.api_secret)
            .with_identity(f"user-{session_id[:8]}")
            .with_name("User")
            .with_grants(
                lkapi.VideoGrants(
                    room_join=True,
                    room=room_name,
                )
            )
            .with_room_config(
                lkapi.RoomConfiguration(
                    agents=[
                        lkapi.RoomAgentDispatch(
                            agent_name="voice-agent",
                            metadata=metadata,
                        )
                    ],
                )
            )
            .to_jwt()
        )
    except Exception as exc:
        logger.error("Failed to generate LiveKit token: {}", exc)
        raise HTTPException(status_code=500, detail=f"Failed to create session: {exc}")

    # Track room → session mapping
    _room_sessions[room_name] = session_id

    logger.info("Session {} created — room={}", session_id, room_name)

    return SessionStartResponse(
        session_id=session_id,
        livekit_url=livekit_url,
        livekit_token=token,
        room_name=room_name,
        status="created",
    )


@router.post("/{session_id}/end", response_model=SessionEndResponse)
async def end_session(session_id: str) -> SessionEndResponse:
    """
    End a voice agent session and trigger post-processing.

    Generates summary, determines sentiment, and delivers webhook.

    Args:
        session_id: The session ID to end.

    Returns:
        SessionEndResponse with transcript, summary, and webhook status.
    """
    logger.info("[END] Ending session {} — SESSION_STORE has {} sessions: {}",
                session_id, len(SESSION_STORE), list(SESSION_STORE.keys()))
    session_mgr = SESSION_STORE.get(session_id)
    if not session_mgr:
        logger.warning("[END] Session {} NOT FOUND in SESSION_STORE. "
                       "This means the agent never joined the room. "
                       "Available sessions: {}", session_id, list(SESSION_STORE.keys()))
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

    settings = get_settings()

    # End the session if still in_progress
    if session_mgr.state.status == "in_progress":
        session_mgr.end_session("completed")

    # Generate summary
    summary = None
    sentiment = None
    try:
        summary_service = SummaryService(settings)
        summary, sentiment = await summary_service.generate_summary(session_mgr.transcript)
        session_mgr.set_summary(summary, sentiment)
    except Exception as exc:
        logger.error("Summary generation failed: {}", exc)
        summary = "Summary generation failed."
        sentiment = "neutral"

    # Calculate cost
    total_cost = 0.0
    cost_breakdown = []
    try:
        cost_results = calculate_call_cost(session_mgr.state, settings)
        total_cost = cost_results.get("total_cost_inr", 0.0)
        cost_breakdown = cost_results.get("breakdown", [])
        
        for brk in cost_breakdown:
            await CallRepository.insert_cost_breakdown(
                call_id=session_id,
                provider=brk["provider"],
                unit_type=brk["unit_type"],
                input_quantity=brk["input_quantity"],
                output_quantity=brk["output_quantity"],
                cached_quantity=brk["cached_quantity"],
                rate_details=brk["rate_details"],
                cost_usd=brk["cost_usd"],
                cost_inr=brk["cost_inr"],
            )
    except Exception as exc:
        logger.error("Failed to calculate/store cost in session API: {}", exc)

    # Deliver webhook
    webhook_status = "skipped"
    webhook_url = session_mgr.state.webhook_url
    if webhook_url:
        try:
            webhook_service = WebhookService(settings)
            payload = session_mgr.to_dict()
            payload["duration_seconds"] = session_mgr.duration_seconds
            payload["total_cost_inr"] = total_cost
            payload["cost_breakdown"] = cost_breakdown
            
            webhook_status = await webhook_service.deliver(
                url=webhook_url,
                event_type="call_ended",
                payload=payload,
                call_id=session_id,
            )
        except Exception as exc:
            logger.error("Webhook delivery failed: {}", exc)
            webhook_status = "failed"
            
    # Save final data to database
    try:
        await CallRepository.update_call(
            session_id,
            status="completed",
            ended_at=session_mgr.state.ended_at,
            duration_seconds=session_mgr.duration_seconds,
            summary=summary,
            sentiment=sentiment,
            webhook_status=webhook_status,
            total_cost_inr=total_cost,
        )
        
        await CallRepository.insert_transcript_record(
            call_id=session_id,
            transcript=[t.model_dump() for t in session_mgr.transcript],
            concise_transcript=session_mgr.state.concise_transcript,
            summary=summary,
            sentiment=sentiment,
        )
    except Exception as exc:
        logger.error("Failed to update database on session end: {}", exc)

    transcript_entries = [
        TranscriptEntryResponse(
            speaker=entry.speaker,
            text=entry.text,
            timestamp=entry.timestamp,
        )
        for entry in session_mgr.transcript
    ]

    logger.info(
        "Session {} ended — duration={:.1f}s, turns={}, webhook={}",
        session_id,
        session_mgr.duration_seconds,
        session_mgr.state.turn_count,
        webhook_status,
    )

    return SessionEndResponse(
        session_id=session_id,
        duration_seconds=session_mgr.duration_seconds,
        transcript=transcript_entries,
        summary=summary,
        sentiment=sentiment,
        webhook_status=webhook_status,
    )


@router.get("/{session_id}/status", response_model=SessionStatusResponse)
async def get_session_status(session_id: str) -> SessionStatusResponse:
    """
    Get current session status.

    Args:
        session_id: The session ID to query.

    Returns:
        SessionStatusResponse with current state.
    """
    logger.debug("[STATUS] Looking up session {} — SESSION_STORE has {} sessions",
                 session_id, len(SESSION_STORE))
    session_mgr = SESSION_STORE.get(session_id)
    if not session_mgr:
        logger.warning("[STATUS] Session {} NOT FOUND. Agent never joined room. "
                       "Available sessions: {}", session_id, list(SESSION_STORE.keys()))
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

    return SessionStatusResponse(
        session_id=session_id,
        status=session_mgr.state.status,
        duration_seconds=session_mgr.duration_seconds,
        turn_count=session_mgr.state.turn_count,
        llm_provider=session_mgr.state.llm_provider,
        stt_provider=session_mgr.state.stt_provider,
        tts_provider=session_mgr.state.tts_provider,
    )


@router.get("/{session_id}/transcript", response_model=SessionTranscriptResponse)
async def get_session_transcript(session_id: str) -> SessionTranscriptResponse:
    """
    Get the conversation transcript for a session.

    Args:
        session_id: The session ID to query.

    Returns:
        SessionTranscriptResponse with transcript entries.
    """
    logger.info("[TRANSCRIPT] Looking up session {} — SESSION_STORE has {} sessions: {}",
                session_id, len(SESSION_STORE), list(SESSION_STORE.keys()))
    session_mgr = SESSION_STORE.get(session_id)
    if not session_mgr:
        logger.error("[TRANSCRIPT] Session {} NOT FOUND in SESSION_STORE. "
                     "ROOT CAUSE: The LiveKit agent worker never received/accepted the job dispatch. "
                     "The session was created (room+token) but the agent entrypoint never ran. "
                     "Check LiveKit server logs for 'failed to send job request' or 'no worker available'. "
                     "Available sessions: {}", session_id, list(SESSION_STORE.keys()))
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

    transcript_entries = [
        TranscriptEntryResponse(
            speaker=entry.speaker,
            text=entry.text,
            timestamp=entry.timestamp,
        )
        for entry in session_mgr.transcript
    ]

    return SessionTranscriptResponse(
        session_id=session_id,
        transcript=transcript_entries,
        turn_count=session_mgr.state.turn_count,
    )
