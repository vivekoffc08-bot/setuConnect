"""
Helper utilities for the voice agent.

General-purpose utility functions used across the codebase.
"""

from __future__ import annotations

import asyncio
import functools
from datetime import datetime, timezone
from typing import Any, Callable, Optional, TypeVar

from loguru import logger

T = TypeVar("T")


def utc_now_iso() -> str:
    """
    Return the current UTC time as an ISO8601 string.

    Returns:
        ISO8601 formatted UTC timestamp.
    """
    return datetime.now(timezone.utc).isoformat()


def safe_get(data: dict, *keys: str, default: Any = None) -> Any:
    """
    Safely traverse nested dictionaries.

    Args:
        data: The root dictionary.
        *keys: Sequence of keys to traverse.
        default: Value to return if any key is missing.

    Returns:
        The value at the nested key path, or default.
    """
    current = data
    for key in keys:
        if not isinstance(current, dict):
            return default
        current = current.get(key, default)
        if current is default:
            return default
    return current


def truncate(text: str, max_length: int = 100, suffix: str = "...") -> str:
    """
    Truncate text to a maximum length with a suffix.

    Args:
        text: The text to truncate.
        max_length: Maximum length before truncation.
        suffix: Suffix to append when truncated.

    Returns:
        Truncated text string.
    """
    if len(text) <= max_length:
        return text
    return text[: max_length - len(suffix)] + suffix


def async_retry(
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 30.0,
    exceptions: tuple = (Exception,),
) -> Callable:
    """
    Decorator for async functions with exponential backoff retry.

    Args:
        max_retries: Maximum number of retry attempts.
        base_delay: Initial delay between retries (seconds).
        max_delay: Maximum delay between retries (seconds).
        exceptions: Tuple of exception types to catch and retry.

    Returns:
        Decorated async function with retry logic.
    """

    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            last_exception: Optional[Exception] = None
            for attempt in range(max_retries + 1):
                try:
                    return await func(*args, **kwargs)
                except exceptions as exc:
                    last_exception = exc
                    if attempt < max_retries:
                        delay = min(base_delay * (2**attempt), max_delay)
                        logger.warning(
                            "Retry {}/{} for {} after {:.1f}s — {}",
                            attempt + 1,
                            max_retries,
                            func.__name__,
                            delay,
                            str(exc),
                        )
                        await asyncio.sleep(delay)
                    else:
                        logger.error(
                            "All {} retries exhausted for {} — {}",
                            max_retries,
                            func.__name__,
                            str(exc),
                        )
            raise last_exception  # type: ignore[misc]

        return wrapper

    return decorator


def format_duration(seconds: float) -> str:
    """
    Format a duration in seconds to a human-readable string.

    Args:
        seconds: Duration in seconds.

    Returns:
        Formatted string like "2m 30s" or "45s".
    """
    if seconds < 60:
        return f"{seconds:.0f}s"
    minutes = int(seconds // 60)
    remaining = int(seconds % 60)
    return f"{minutes}m {remaining}s"
