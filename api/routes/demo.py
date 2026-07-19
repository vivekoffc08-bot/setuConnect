from __future__ import annotations

import jwt
from typing import Optional
from fastapi import APIRouter, HTTPException, Depends, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from config.settings import get_settings
from api.services.demo_token_store import token_store
from api.models.call import CallTriggerRequest, CallTriggerResponse
from api.routes.call import trigger_call

router = APIRouter(prefix="/demo", tags=["demo"])

class DemoTriggerRequest(BaseModel):
    token: str = Field(description="JWT authentication token for this demo")
    phone_number: str = Field(description="The phone number to call")

@router.post("/trigger-call", response_model=CallTriggerResponse)
async def trigger_demo_call(request: DemoTriggerRequest) -> CallTriggerResponse:
    """
    Trigger a call from a demo page using a one-time JWT token.
    Validates the token, ensures it hasn't been used, marks it as used,
    and then proxies the request to the main /api/calls endpoint.
    """
    settings = get_settings()
    secret = settings.demo.token_secret
    
    if not secret:
        raise HTTPException(status_code=500, detail="Demo token secret not configured")

    # 1. Verify token signature and expiry
    try:
        payload = jwt.decode(request.token, secret, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Demo link has expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid demo token")

    # 2. Extract JTI (JWT ID) and prompt
    jti = payload.get("jti")
    prompt = payload.get("prompt")
    agent_id = payload.get("agent_id", "demo-agent")
    
    if not jti:
        raise HTTPException(status_code=401, detail="Invalid token: missing JTI")

    # 3. Check single-use constraint
    if await token_store.is_used(jti):
        raise HTTPException(status_code=403, detail="This demo link has already been used")

    # 4. Mark as used (Atomic-ish due to asyncio.Lock)
    if not await token_store.mark_used(jti):
        raise HTTPException(status_code=403, detail="This demo link has already been used")

    # 5. Delegate to the internal trigger_call route
    # We construct a CallTriggerRequest using the payload from the verified token
    call_req = CallTriggerRequest(
        number=request.phone_number,
        prompt=prompt,
        agent_id=agent_id,
        webhook_url=payload.get("webhook_url")
    )
    
    return await trigger_call(call_req)
