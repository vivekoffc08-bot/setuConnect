import uvicorn
import threading
import asyncio
from fastapi import FastAPI

app = FastAPI()

async def run():
    config = uvicorn.Config(app=app, host="0.0.0.0", port=7218)
    server = uvicorn.Server(config)
    try:
        await server.serve()
    except Exception as e:
        print("Uvicorn Error:", repr(e))

t = threading.Thread(target=lambda: asyncio.run(run()))
t.start()
t.join()
