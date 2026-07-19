"""
FastAPI application — mounts all routes and serves the frontend.

This is a thin API layer that:
- Serves the single-file frontend at /
- Provides REST API endpoints for session management
- Provides config endpoints for frontend dropdown population
- Adds CORS middleware for development
"""

from __future__ import annotations

from pathlib import Path

import jwt
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from loguru import logger

from config.settings import get_settings
from api.services.demo_token_store import token_store

from api.routes import config, health, session, call, demo

# Create FastAPI app
app = FastAPI(
    title="VoiceAI Agent API",
    description="Backend API for the VoiceAI LiveKit Agent",
    version="1.0.0",
)

# Enable CORS for the frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Adjust in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(health.router)
app.include_router(config.router)
app.include_router(session.router)
app.include_router(call.router)
app.include_router(demo.router)

# Determine frontend path
FRONTEND_DIR = Path(__file__).parent.parent / "frontend"


@app.get("/")
async def serve_frontend() -> FileResponse:
    """
    Disabled root route to prevent public access.
    """
    raise HTTPException(status_code=404, detail="Not Found")


@app.get("/demo.html")
async def serve_demo_page(t: str = None) -> FileResponse:
    """
    Serve the original dashboard index.html at /demo.html if the JWT token is valid and not already used.
    """
    if not t:
        raise HTTPException(status_code=401, detail="Missing demo token (parameter 't')")
    
    settings = get_settings()
    secret = settings.demo.token_secret
    
    try:
        payload = jwt.decode(t, secret, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Demo link has expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid demo token")
        
    jti = payload.get("jti")
    if not jti or await token_store.is_used(jti):
        raise HTTPException(status_code=403, detail="This demo link has already been used")
        
    # Mark token as used to enforce single-use constraint
    await token_store.mark_used(jti)
        
    index_path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Dashboard index.html not found")
        
    return FileResponse(str(index_path), media_type="text/html")




@app.on_event("startup")
async def startup_event() -> None:
    """Initialize resources on startup."""
    logger.info("VoiceAI Agent API starting up")
    logger.info("Frontend directory: {}", FRONTEND_DIR)
    logger.info("API docs available at: /docs")

    # Initialize database connection pool
    try:
        from db.connection import init_pool
        pool = await init_pool()
        if pool:
            logger.info("Database connection pool initialized")
        else:
            logger.warning("Database not configured — DB features disabled")
    except Exception as exc:
        logger.error("Database pool initialization failed: {}", exc)
        logger.warning("Continuing without DB — call data will not be persisted")


@app.on_event("shutdown")
async def shutdown_event() -> None:
    """Clean up resources on shutdown."""
    logger.info("VoiceAI Agent API shutting down")

    # Close database pool
    try:
        from db.connection import close_pool
        await close_pool()
    except Exception as exc:
        logger.error("Error closing database pool: {}", exc)
