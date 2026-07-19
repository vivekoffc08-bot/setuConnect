from __future__ import annotations

from fastapi import APIRouter, HTTPException
from loguru import logger

from api.models.call import OutboundCallRequest, OutboundCallResponse
from config.settings import get_settings
from sip.outbound import OutboundDialer


router = APIRouter(prefix="/api/call", tags=["call"])


@router.post("/outbound", response_model=OutboundCallResponse)
async def initiate_outbound_call(request: OutboundCallRequest) -> OutboundCallResponse:
    """
    Initiate an outbound SIP call.
    
    Creates a LiveKit room, dispatches the agent, and dials the target phone number.
    """
    settings = get_settings()
    
    if not settings.sip.sip_enabled:
        raise HTTPException(status_code=503, detail="SIP trunking is not enabled on this server.")
        
    if not settings.sip.sip_outbound_trunk_id:
        raise HTTPException(
            status_code=503, 
            detail="SIP_OUTBOUND_TRUNK_ID is not configured. Run the setup script."
        )

    # Use default system prompt if not provided
    system_prompt = request.system_prompt
    if not system_prompt:
        try:
            with open(settings.agent.system_prompt_file, "r", encoding="utf-8") as f:
                system_prompt = f.read()
        except Exception as e:
            logger.warning(f"Could not read default system prompt: {e}")
            system_prompt = "You are a helpful voice assistant. Please keep your answers concise."

    dialer = OutboundDialer(settings)
    
    try:
        result = await dialer.dial(
            phone_number=request.phone_number,
            system_prompt=system_prompt,
            llm_provider=request.llm_provider,
            llm_model=request.llm_model,
            stt_provider=request.stt_provider,
            tts_provider=request.tts_provider,
            tts_voice=request.tts_voice,
            language=request.language,
            agent_id=f"sip-agent-{uuid.uuid4().hex[:8]}", # Generate dynamic agent ID
            webhook_url=request.webhook_url,
        )
        
        return OutboundCallResponse(**result)
        
    except ValueError as e:
        logger.error(f"Validation error during outbound call: {e}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to initiate outbound call: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to initiate call: {e}")


from api.models.call import CallTriggerRequest, CallTriggerResponse
import uuid
from db.repository import CallRepository

@router.post("s", response_model=CallTriggerResponse)
async def trigger_call(request: CallTriggerRequest) -> CallTriggerResponse:
    """
    Simplified API for triggering an outbound call (Part C).
    
    Accepts a phone number and optional prompt, initiates the SIP call,
    and returns a call_id immediately.
    """
    settings = get_settings()
    
    if not settings.sip.sip_enabled:
        raise HTTPException(status_code=503, detail="SIP trunking is not enabled.")
        
    if not settings.sip.sip_outbound_trunk_id:
        raise HTTPException(status_code=503, detail="SIP_OUTBOUND_TRUNK_ID not configured.")

    call_id = str(uuid.uuid4())
    system_prompt = request.prompt
    
    # Use default system prompt if not provided
    if not system_prompt:
        try:
            with open(settings.agent.system_prompt_file, "r", encoding="utf-8") as f:
                system_prompt = f.read()
        except Exception as e:
            logger.warning(f"Could not read default system prompt: {e}")
            system_prompt = "You are a helpful voice assistant. Please keep your answers concise."

    # Insert initial dialing record in DB
    try:
        await CallRepository.insert_call(
            call_id=call_id,
            agent_id=request.agent_id,
            status="dialing",
            phone_number=request.number,
            system_prompt=system_prompt,
            webhook_url=request.webhook_url,
            session_id=call_id, # Link session to call
        )
    except Exception as e:
        logger.warning(f"Failed to insert DB record before dial: {e}")

    dialer = OutboundDialer(settings)
    try:
        # We pass the pre-generated session_id so agent.py and LiveKit use it
        result = await dialer.dial(
            phone_number=request.number,
            system_prompt=system_prompt,
            agent_id=request.agent_id or f"sip-agent-{uuid.uuid4().hex[:8]}",
            session_id_override=call_id, # Assuming OutboundDialer needs to support this
            webhook_url=request.webhook_url,
        )
        return CallTriggerResponse(
            call_id=call_id,
            session_id=call_id,
            phone_number=request.number,
            agent_id=request.agent_id or "default",
            system_prompt=system_prompt,
            status="dialing"
        )
        
    except ValueError as e:
        logger.error(f"Validation error during outbound call: {e}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to initiate outbound call: {e}")
        # Update DB to failed if it crashed here
        await CallRepository.update_call(call_id, status="failed", disconnect_reason=str(e))
        raise HTTPException(status_code=500, detail=f"Failed to initiate call: {e}")
