import asyncio
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from livekit import api as lkapi
from config.settings import get_settings

async def main():
    settings = get_settings()
    lk = lkapi.LiveKitAPI(settings.livekit.url, settings.livekit.api_key, settings.livekit.api_secret)
    trunks_to_delete = ["ST_kMrqFzMcCzLu", "ST_ypPXux2zPvCk", "ST_nquGqVytLbFE"]
    for t in trunks_to_delete:
        print(f"Deleting trunk {t}")
        try:
            await lk.sip.delete_sip_trunk(lkapi.DeleteSIPTrunkRequest(sip_trunk_id=t))
        except Exception as e:
            print(f"Error deleting {t}: {e}")
    await lk.aclose()

if __name__ == "__main__":
    asyncio.run(main())
