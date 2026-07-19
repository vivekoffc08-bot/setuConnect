import asyncio
from livekit import api
from livekit.protocol.room import DeleteRoomRequest, ListRoomsRequest

async def main():
    async with api.LiveKitAPI() as lkapi:
        rooms_res = await lkapi.room.list_rooms(ListRoomsRequest())
        rooms = rooms_res.rooms
        print(f"Active rooms: {len(rooms)}")
        for r in rooms:
            print(f"- {r.name} (participants: {r.num_participants})")
            await lkapi.room.delete_room(DeleteRoomRequest(room=r.name))
            print(f"  Deleted room: {r.name}")

asyncio.run(main())
