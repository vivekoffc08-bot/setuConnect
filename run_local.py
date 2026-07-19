"""
Local development entrypoint.

Starts both the LiveKit Agent worker and the FastAPI server
in the same process for easy local testing.

Usage:
    python run_local.py
"""

from __future__ import annotations

import asyncio
import math
import sys
import typing
from dotenv import load_dotenv

# Load .env file into os.environ so LiveKit SDK can find LIVEKIT_URL
load_dotenv()

# Monkey patch for Python 3.9 compatibility:
# livekit-agents 1.3+ mistakenly imports TypeAlias from typing instead of typing_extensions
if not hasattr(typing, "TypeAlias"):
    try:
        from typing_extensions import TypeAlias
        typing.TypeAlias = TypeAlias
    except ImportError:
        pass

import uvicorn
from livekit.agents import cli, JobExecutorType, WorkerOptions
from loguru import logger

from agent.core.agent import VoiceAgent
from agent.utils.logger import setup_logging
from api.main import app
from config.settings import get_settings


async def run_fastapi() -> None:
    """Run the FastAPI server."""
    settings = get_settings()
    config = uvicorn.Config(
        app=app,
        host=settings.api.host,
        port=settings.api.port,
        log_level="warning",  # Handled by loguru intercept
    )
    server = uvicorn.Server(config)
    logger.info("Starting FastAPI server on http://{}:{}", settings.api.host, settings.api.port)
    await server.serve()


def _prewarm_process(proc) -> None:
    """Pre-load heavy models inside the child worker process.

    This runs once per spawned process before any job is accepted,
    ensuring the Silero VAD download / load doesn't eat into
    the initialize_process_timeout.
    """
    try:
        from livekit.plugins import silero
        silero.VAD.load()
    except Exception:
        pass


def run_agent_worker() -> None:
    """Run the LiveKit Agent worker using the CLI runner."""
    # Pre-load the Silero VAD model in the parent process too,
    # so the file is cached on disk for child processes.
    try:
        from livekit.plugins import silero
        silero.VAD.load()
        logger.info("Silero VAD model pre-loaded successfully")
    except Exception as exc:
        logger.warning("Failed to pre-load Silero VAD: {}", exc)

    # Factory entrypoint: creates a fresh VoiceAgent per job
    # to avoid stale cross-session references in thread mode.
    async def entrypoint(ctx):
        agent = VoiceAgent()
        await agent.entrypoint(ctx)

    options = WorkerOptions(
        entrypoint_fnc=entrypoint,
        agent_name="voice-agent",
        prewarm_fnc=_prewarm_process,
        initialize_process_timeout=30.0,  # give providers more time to load
        load_threshold=math.inf,  # disable load-based rejection — agent is I/O-bound
        num_idle_processes=2,  # reduced from default 4 to save memory
        job_executor_type=JobExecutorType.THREAD,  # CRITICAL: run in-process so SESSION_STORE is shared with FastAPI
    )
    logger.info("Starting LiveKit Agent worker")
    # cli.run_app handles the asyncio event loop for the worker
    cli.run_app(options)


if __name__ == "__main__":
    settings = get_settings()
    setup_logging(level=settings.log.level, log_format=settings.log.format)

    # Note: livekit.agents.cli.run_app creates its own event loop and runs forever.
    # To run both in the same process, we need to start the FastAPI server as a background task
    # in the loop that livekit CLI will create, OR we run them in separate processes.
    # For simplicity of a single entrypoint script, we'll use a hack to start the uvicorn server
    # in a separate thread.
    
    import threading

    def start_api() -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(run_fastapi())

    api_thread = threading.Thread(target=start_api, daemon=True)
    api_thread.start()

    try:
        run_agent_worker()
    except KeyboardInterrupt:
        logger.info("Shutting down...")
        sys.exit(0)
