import asyncio
from livekit import api
from livekit.protocol.room import DeleteRoomRequest

async def main():
    print("DeleteRoomRequest:", DeleteRoomRequest(room="test_room"))

asyncio.run(main())
