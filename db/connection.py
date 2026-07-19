"""
Database connection pool — async PostgreSQL via asyncpg.

Manages a single connection pool for the application lifetime.
Initialized on FastAPI startup, closed on shutdown.

Security: Uses parameterized queries only (via asyncpg's native
prepared-statement protocol). No string concatenation for SQL.
"""

import asyncio
from typing import Any, Callable, Coroutine, Optional, TypeVar

import asyncpg
from loguru import logger

from config.settings import get_settings

# Module-level singletons
_pool: Optional[asyncpg.Pool] = None
_main_loop: Optional[asyncio.AbstractEventLoop] = None

T = TypeVar("T")


async def init_pool() -> asyncpg.Pool:
    """
    Initialize the asyncpg connection pool.

    Called once during FastAPI startup. Uses DSN from settings.
    Raises on connection failure so the service won't start
    with a broken DB link (fail-safe).

    Returns:
        The initialized connection pool.
    """
    global _pool, _main_loop
    if _pool is not None:
        return _pool

    # Store the main FastAPI event loop reference
    _main_loop = asyncio.get_running_loop()

    settings = get_settings()
    db = settings.database

    if not db.host:
        logger.warning("DATABASE_HOST not configured — DB features disabled")
        return None  # type: ignore[return-value]

    dsn = (
        f"postgresql://{db.user}:{db.password}"
        f"@{db.host}:{db.port}/{db.name}"
    )
    # OVH cloud PostgreSQL requires SSL
    ssl_mode = db.ssl_mode or "require"

    try:
        _pool = await asyncpg.create_pool(
            dsn=dsn,
            min_size=2,
            max_size=10,
            ssl=ssl_mode,
            command_timeout=30,
        )
        logger.info(
            "Database pool initialized — host={}, db={}, pool_size=2-10",
            db.host,
            db.name,
        )
        return _pool
    except Exception as exc:
        logger.error("Failed to initialize database pool: {}", exc)
        raise


async def close_pool() -> None:
    """Close the connection pool on shutdown."""
    global _pool, _main_loop
    if _pool is not None:
        await _pool.close()
        _pool = None
        _main_loop = None
        logger.info("Database pool closed")


def get_pool() -> Optional[asyncpg.Pool]:
    """
    Return the current connection pool.

    Returns None if the pool hasn't been initialized
    or DB is not configured. Callers should check for None
    and degrade gracefully.
    """
    return _pool


def get_main_loop() -> Optional[asyncio.AbstractEventLoop]:
    """Return the main FastAPI event loop."""
    return _main_loop


async def run_on_db(coro: Coroutine[Any, Any, T]) -> T:
    """
    Run an asyncpg coroutine on the main event loop.
    
    If called from a different event loop (e.g. a LiveKit agent thread),
    this will delegate execution to the main FastAPI loop where the
    connection pool lives, preventing "attached to a different loop" errors.
    
    Args:
        coro: The coroutine to execute.
    
    Returns:
        The result of the coroutine.
    """
    current_loop = asyncio.get_running_loop()
    if _main_loop and current_loop != _main_loop:
        # Schedule the coroutine on the main loop and wrap the concurrent.futures.Future
        future = asyncio.run_coroutine_threadsafe(coro, _main_loop)
        return await asyncio.wrap_future(future)
    else:
        # Execute directly if already on the main loop or _main_loop is None
        return await coro
