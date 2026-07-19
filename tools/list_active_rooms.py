import asyncio
import os
from livekit import api
from livekit.protocol.room import ListRoomsRequest, ListParticipantsRequest

async def main():
    # Attempt to use local environment variables or default to settings
    from dotenv import load_dotenv
    load_dotenv()
    
    url = os.getenv("LIVEKIT_URL", "http://127.0.0.1:7880")
    api_key = os.getenv("LIVEKIT_API_KEY", "devkey")
    api_secret = os.getenv("LIVEKIT_API_SECRET", "secret")
    
    print(f"Connecting to LiveKit server at {url}...")
    
    try:
        async with api.LiveKitAPI(url, api_key, api_secret) as lkapi:
            rooms_res = await lkapi.room.list_rooms(ListRoomsRequest())
            rooms = rooms_res.rooms
            
            if not rooms:
                print("\n✅ No active rooms found. (0 active connections)")
                return
                
            print(f"\n📡 Found {len(rooms)} active room(s):")
            
            for room in rooms:
                print(f"\n--- Room: {room.name} ---")
                print(f"Created At: {room.creation_time}")
                
                if room.num_participants == 0:
                    print("  Participants: 0 (Room is scheduled for garbage collection)")
                    continue
                    
                participants_res = await lkapi.room.list_participants(ListParticipantsRequest(room=room.name))
                participants = participants_res.participants
                
                print(f"  Participants ({len(participants)}):")
                for p in participants:
                    role = "🤖 AI Agent" if p.identity.startswith("agent-") else "📞 Human/SIP Caller"
                    print(f"    - [{role}] Identity: {p.identity} (State: {p.state})")
                    
    except Exception as e:
        print(f"\n❌ Failed to query LiveKit API: {e}")

if __name__ == "__main__":
    asyncio.run(main())
