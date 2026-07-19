import asyncio
import os
import sys

from loguru import logger

# Add the parent directory to sys.path so we can import from config
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.settings import get_settings
from sip.trunk import SipTrunkManager


async def main():
    logger.info("Setting up LiveKit SIP Outbound Trunk...")
    settings = get_settings()

    if not settings.sip.sip_enabled:
        logger.error("SIP is not enabled. Set SIP_ENABLED=true in .env")
        sys.exit(1)

    if not settings.sip.exotel_sip_host:
        logger.error("EXOTEL_SIP_HOST is not set in .env")
        sys.exit(1)

    manager = SipTrunkManager(settings)

    # List existing trunks
    logger.info("Checking existing trunks...")
    try:
        trunks = await manager.list_trunks()
        for t in trunks:
            logger.info("Found trunk: id={}, name={}, numbers={}", t.sip_trunk_id, getattr(t, "name", ""), getattr(t, "numbers", []))
            if getattr(t, "name", "") == "exotel-outbound":
                logger.warning("An exotel-outbound trunk already exists! ID: {}", t.sip_trunk_id)
                logger.warning("Please update SIP_OUTBOUND_TRUNK_ID in .env with this ID.")
                return
    except Exception as exc:
        logger.warning("Could not list existing trunks: {}", exc)

    # Create new trunk
    try:
        trunk_id = await manager.create_outbound_trunk()
        logger.success("==================================================")
        logger.success("✅ Successfully created outbound SIP trunk!")
        logger.success("Trunk ID: {}", trunk_id)
        logger.success("==================================================")
        logger.info("Please add the following line to your .env file:")
        logger.info(f"SIP_OUTBOUND_TRUNK_ID={trunk_id}")
        logger.info("Then restart the voiceai service: systemctl restart chanakya-voiceai")
    except Exception as exc:
        logger.error("Failed to set up trunk: {}", exc)
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
