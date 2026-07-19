"""
Webhook service — async webhook delivery with HMAC signing and retry.

Delivers session data (transcript + summary) to user-provided webhook
URLs with HMAC-SHA256 signature verification, exponential backoff retry,
and comprehensive logging.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any, Dict, Literal, Optional

import httpx
from loguru import logger

from agent.utils.helpers import utc_now_iso
from config.settings import Settings

WebhookStatus = Literal["delivered", "failed", "skipped"]


class WebhookService:
    """
    Async webhook delivery with HMAC-SHA256 signing and retry logic.

    Delivers POST payloads to user-configured webhook URLs with:
    - HMAC-SHA256 signature in X-Webhook-Signature header
    - 3 retries with exponential backoff (1s, 2s, 4s)
    - Full logging of every attempt and result
    """

    def __init__(self, settings: Settings) -> None:
        """
        Initialize the webhook service.

        Args:
            settings: Application settings with webhook config.
        """
        self._settings = settings
        self._secret = settings.webhook.secret
        self._max_retries = settings.webhook.max_retries
        self._timeout = settings.webhook.timeout_seconds

    def _sign_payload(self, payload_bytes: bytes) -> str:
        """
        Generate HMAC-SHA256 signature for a payload.

        Args:
            payload_bytes: The raw JSON bytes to sign.

        Returns:
            Hex-encoded HMAC-SHA256 signature.
        """
        return hmac.new(
            self._secret.encode("utf-8"),
            payload_bytes,
            hashlib.sha256,
        ).hexdigest()

    async def deliver(
        self,
        url: str,
        event_type: str,
        payload: Dict[str, Any],
        call_id: Optional[str] = None,
    ) -> WebhookStatus:
        """
        Deliver a webhook payload to the specified URL.

        Args:
            url: The webhook URL to POST to.
            event_type: "call_started" or "call_ended" (Retell-style)
            payload: The payload dictionary to send inside {"event": event_type, "call": payload}.
            call_id: For DB failure logging

        Returns:
            Delivery status: "delivered", "failed", or "skipped".
        """
        if not url or not url.strip():
            logger.info("No webhook URL configured — skipping delivery")
            return "skipped"

        # Retell-style envelope
        wrapped_payload = {
            "event": event_type,
            "call": payload
        }

        # Serialize payload
        payload_bytes = json.dumps(wrapped_payload, default=str).encode("utf-8")
        signature = self._sign_payload(payload_bytes)

        headers = {
            "Content-Type": "application/json",
            "X-Webhook-Signature": f"sha256={signature}",
            "X-Webhook-Timestamp": utc_now_iso(),
            "User-Agent": "VoiceAI-Agent/1.0",
        }

        last_error = None
        # Retry backoff: immediate(0), 30s, 300s (5m)
        delays = [0, 30, 300]
        
        # Max retries can be bound by config but we'll use our defined backoff for up to 3 retries
        actual_retries = min(self._max_retries, len(delays))

        for attempt in range(actual_retries + 1):
            if attempt > 0:
                delay = delays[attempt - 1]
                logger.info("Retrying webhook {} in {}s...", event_type, delay)
                import asyncio
                await asyncio.sleep(delay)

            try:
                logger.info(
                    "Webhook delivery attempt {}/{} to {} (event={})",
                    attempt + 1,
                    actual_retries + 1,
                    url,
                    event_type
                )

                async with httpx.AsyncClient(timeout=float(self._timeout)) as client:
                    response = await client.post(
                        url,
                        content=payload_bytes,
                        headers=headers,
                    )

                if response.status_code < 300:
                    logger.info(
                        "Webhook {} delivered successfully — status={}, url={}",
                        event_type,
                        response.status_code,
                        url,
                    )
                    return "delivered"
                else:
                    last_error = f"HTTP {response.status_code}: {response.text[:200]}"
                    logger.warning(
                        "Webhook delivery got non-success status: {}",
                        last_error,
                    )

            except httpx.TimeoutException as exc:
                last_error = f"Timeout: {exc}"
                logger.warning("Webhook delivery timeout on attempt {}: {}", attempt + 1, exc)
            except httpx.RequestError as exc:
                last_error = f"Request error: {exc}"
                logger.warning("Webhook delivery error on attempt {}: {}", attempt + 1, exc)
            except Exception as exc:
                last_error = f"Unexpected error: {exc}"
                logger.error("Unexpected webhook error on attempt {}: {}", attempt + 1, exc)

        logger.error(
            "All {} webhook delivery attempts failed for {} — last error: {}",
            actual_retries + 1,
            url,
            last_error,
        )
        
        # Log failure to DB
        if call_id:
            try:
                from db.repository import CallRepository
                await CallRepository.insert_webhook_failure(
                    call_id=call_id,
                    webhook_url=url,
                    event_type=event_type,
                    payload=wrapped_payload,
                    error_message=last_error or "Unknown error",
                    attempts=actual_retries + 1,
                )
            except Exception as db_exc:
                logger.error("Failed to log webhook failure to DB: {}", db_exc)

        return "failed"
