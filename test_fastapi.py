import asyncio
import sys
sys.path.append(".")
from api.models.session import SessionStartRequest
from api.routes.session import start_session
from fastapi import Request

async def main():
    req = SessionStartRequest(
        llm_provider="sarvam",
        llm_model="sarvam-30b",
        stt_provider="deepgram",
        tts_provider="sarvam",
        tts_voice="shreya",
        language="en-IN",
        system_prompt="You are Eva",
        webhook_url=None,
        demo_token="eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9.eyJqdGkiOiIxZGY1ZTgxMS1hMDI1LTQxOWQtYjBmMC01NzJlYjE5ZGE2ODkiLCJleHAiOjE3ODQyNzA5MjEsInByb21wdCI6IllvdSBhcmUgRXZhLCBhIGhlbHBmdWwgY3VzdG9tZXIgc3VwcG9ydCBhZ2VudCBmb3IgU3RyYXRlZ2ljIEVSUC4iLCJhZ2VudF9pZCI6ImRlbW8tYWdlbnQtNlx1MjAxZCAgIC0td2ViaG9vayBodHRwczovL3N0cmF0ZWdpY2VycC5jZW50aWxvcXV5LmNvbS9ydW50aW1lL3dlYmhvb2svYThhYzA5MjYtZGE5OS00ZDA0LWIzOGEtNGUyOWYxZDQ0M2FkL3dlYmhvb2tUcmlnZ2VyLzgwN2E4YmZhLWRlYWEtNDZmYy1hNWU0LWUxNmQ2MTY5N2QwNyJ9.4nUVC7YOYvrlP8nZ38xDUCrSlu8hMslwMGcd-LN0auY"
    )
    try:
        res = await start_session(req)
        print("Success:", res)
    except Exception as e:
        print("Exception:")
        import traceback
        traceback.print_exc()

asyncio.run(main())
