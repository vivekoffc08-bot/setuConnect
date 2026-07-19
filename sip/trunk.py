"""
SIP Trunk Management.

Registers and manages outbound SIP trunks in LiveKit
for Exotel integration.
"""

from __future__ import annotations

from livekit import api as lkapi
from loguru import logger

from config.settings import Settings


class SipTrunkManager:
    """Manages the SIP trunk connection to Exotel via LiveKit API."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def create_outbound_trunk(self) -> str:
        """
        Register an outbound SIP trunk in LiveKit using Exotel credentials.

        Returns:
            The generated SIP trunk ID from LiveKit.

        Raises:
            ValueError: If required SIP credentials are missing.
            RuntimeError: If trunk creation fails.
        """
        sip = self.settings.sip
        if not sip.exotel_sip_host:
            raise ValueError("EXOTEL_SIP_HOST is required to create an outbound trunk")

        lk = lkapi.LiveKitAPI(
            self.settings.livekit.url,
            self.settings.livekit.api_key,
            self.settings.livekit.api_secret,
        )

        try:
            trunk = await lk.sip.create_sip_outbound_trunk(
                lkapi.CreateSIPOutboundTrunkRequest(
                    trunk=lkapi.SIPOutboundTrunkInfo(
                        name="exotel-outbound",
                        address=f"{sip.exotel_sip_host}:5070" if ":" not in sip.exotel_sip_host else sip.exotel_sip_host,
                        numbers=[sip.exotel_did_number or ""],
                        auth_username=sip.exotel_sip_username or "",
                        auth_password=sip.exotel_sip_password or "",
                        transport=lkapi.SIPTransport.SIP_TRANSPORT_TCP,
                    )
                )
            )
            trunk_id = trunk.sip_trunk_id
            logger.info("Outbound SIP trunk created — id={}", trunk_id)
            return trunk_id
        except Exception as exc:
            logger.error("Failed to create outbound SIP trunk: {}", exc)
            raise RuntimeError(f"Trunk creation failed: {exc}") from exc
        finally:
            await lk.aclose()

    async def list_trunks(self) -> list:
        """List all SIP trunks registered in LiveKit."""
        lk = lkapi.LiveKitAPI(
            self.settings.livekit.url,
            self.settings.livekit.api_key,
            self.settings.livekit.api_secret,
        )
        try:
            result = await lk.sip.list_sip_trunk(lkapi.ListSIPTrunkRequest())
            return list(result.items) if hasattr(result, "items") else []
        finally:
            await lk.aclose()
