"""
Structured logging configuration using loguru.

Configures loguru for structured JSON or text output, and installs an
intercept handler to capture stdlib logging (used by LiveKit SDK,
uvicorn, etc.) into the loguru pipeline.
"""

from __future__ import annotations

import logging
import sys
from typing import Optional

from loguru import logger


class InterceptHandler(logging.Handler):
    """
    Intercept handler that routes stdlib logging records into loguru.

    This ensures that logs from third-party libraries (LiveKit SDK,
    uvicorn, httpx, etc.) all flow through loguru's formatting and
    filtering pipeline.
    """

    def emit(self, record: logging.LogRecord) -> None:
        """
        Forward a stdlib LogRecord to loguru.

        Args:
            record: The stdlib log record to forward.
        """
        # Get the corresponding loguru level
        try:
            level = logger.level(record.levelname).name
        except ValueError:
            level_no = record.levelno
            if level_no >= 50:
                level = "CRITICAL"
            elif level_no >= 40:
                level = "ERROR"
            elif level_no >= 30:
                level = "WARNING"
            elif level_no >= 20:
                level = "INFO"
            else:
                level = "DEBUG"

        # Find the caller from where the logged message originated
        frame, depth = logging.currentframe(), 2
        while frame and frame.f_code.co_filename == logging.__file__:
            frame = frame.f_back  # type: ignore[assignment]
            depth += 1

        logger.opt(depth=depth, exception=record.exc_info).log(
            level, record.getMessage()
        )


def setup_logging(
    level: str = "INFO",
    log_format: str = "json",
    logger_name: Optional[str] = None,
) -> None:
    """
    Configure loguru-based structured logging for the application.

    Removes default loguru handler, adds console + file handlers.
    File handlers provide full detailed logs for debugging.

    Log files (in logs/ directory):
        - voiceai.log       — ALL logs (DEBUG+), full detail, rotated daily
        - voiceai_error.log — ERROR+ only, for quick issue spotting
        - voiceai_sessions.log — Session lifecycle events only

    Args:
        level: Log level string (DEBUG, INFO, WARNING, ERROR, CRITICAL).
        log_format: Output format — "json" for structured JSON, "text" for plain.
        logger_name: Unused, kept for interface compatibility.
    """
    from pathlib import Path

    # Determine log directory (relative to project root)
    log_dir = Path(__file__).parent.parent.parent / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    # Remove default loguru handler
    logger.remove()

    # ── 1. Console handler (captured by systemd → nohup.out) ──
    if log_format.lower() == "json":
        # Structured JSON format for production
        logger.add(
            sys.stdout,
            level=level.upper(),
            format="{message}",
            serialize=True,  # loguru built-in JSON serialization
        )
    else:
        # Human-readable text format for development
        logger.add(
            sys.stdout,
            level=level.upper(),
            format=(
                "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
                "<level>{level: <8}</level> | "
                "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
                "<level>{message}</level>"
            ),
            colorize=True,
        )

    # ── 2. Main log file — ALL logs at DEBUG level (full detail) ──
    _file_format = (
        "{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | "
        "{name}:{function}:{line} | {message}"
    )
    logger.add(
        str(log_dir / "voiceai.log"),
        level="DEBUG",
        format=_file_format,
        rotation="20 MB",       # rotate when file hits 20 MB
        retention="7 days",     # keep logs for 7 days
        compression="gz",      # compress rotated files
        encoding="utf-8",
        enqueue=True,           # thread-safe async writes
        backtrace=True,         # full traceback on exceptions
        diagnose=True,          # variable values in tracebacks
    )

    # ── 3. Error-only log file — quick view of problems ──
    logger.add(
        str(log_dir / "voiceai_error.log"),
        level="ERROR",
        format=_file_format,
        rotation="10 MB",
        retention="30 days",
        compression="gz",
        encoding="utf-8",
        enqueue=True,
        backtrace=True,
        diagnose=True,
    )

    # ── 4. Session log — filter for session lifecycle events ──
    def _session_filter(record: dict) -> bool:
        """Only log messages from session-related modules."""
        name = record.get("name", "")
        msg = record.get("message", "").lower()
        return (
            "session" in name
            or "session" in msg
            or "room" in msg
            or "entrypoint" in msg
            or "agent.core" in name
        )

    logger.add(
        str(log_dir / "voiceai_sessions.log"),
        level="DEBUG",
        format=(
            "{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | "
            "{name}:{function}:{line} | {message}"
        ),
        filter=_session_filter,
        rotation="10 MB",
        retention="14 days",
        compression="gz",
        encoding="utf-8",
        enqueue=True,
    )

    # Install intercept handler on the stdlib root logger
    logging.basicConfig(handlers=[InterceptHandler()], level=0, force=True)

    # Suppress noisy third-party loggers
    for noisy_logger_name in [
        "httpx", "httpcore", "urllib3", "websockets",
        "watchfiles", "multipart", "asyncio",
    ]:
        logging.getLogger(noisy_logger_name).setLevel(logging.WARNING)

    logger.info("Logging configured — level={}, format={}", level, log_format)
    logger.info(
        "Log files: voiceai.log (all), voiceai_error.log (errors), "
        "voiceai_sessions.log (sessions) → {}",
        log_dir,
    )

