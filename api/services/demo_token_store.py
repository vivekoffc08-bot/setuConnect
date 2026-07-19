"""
Demo Token Store — manages single-use JWT tokens.

Maintains a flat file of used tokens to prevent replay attacks
and enforce single-use links. Periodically prunes expired tokens.
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Set

from loguru import logger
from config.settings import get_settings
import jwt


class DemoTokenStore:
    """
    In-memory Set backed by a flat file to track used demo tokens.
    Tokens are JTI (JWT ID) strings.
    """

    def __init__(self, filepath: str = "data/used_demo_tokens.txt") -> None:
        self.filepath = Path(filepath)
        self.used_tokens: Set[str] = set()
        self._lock = asyncio.Lock()
        self._load_from_file()

    def _load_from_file(self) -> None:
        """Load previously used tokens from file."""
        if not self.filepath.exists():
            # Create data dir if needed
            self.filepath.parent.mkdir(parents=True, exist_ok=True)
            self.filepath.touch()
            return

        try:
            with open(self.filepath, "r", encoding="utf-8") as f:
                for line in f:
                    token = line.strip()
                    if token:
                        self.used_tokens.add(token)
            logger.info("Loaded {} used demo tokens from file", len(self.used_tokens))
        except Exception as exc:
            logger.error("Failed to load demo tokens from {}: {}", self.filepath, exc)

    async def mark_used(self, jti: str) -> bool:
        """
        Mark a token ID as used. Returns True if successful,
        False if the token was already used.
        """
        async with self._lock:
            if jti in self.used_tokens:
                return False
                
            self.used_tokens.add(jti)
            try:
                # Append to file
                with open(self.filepath, "a", encoding="utf-8") as f:
                    f.write(f"{jti}\n")
                return True
            except Exception as exc:
                logger.error("Failed to write token {} to file: {}", jti, exc)
                return False

    async def is_used(self, jti: str) -> bool:
        """Check if a token ID has been used."""
        async with self._lock:
            return jti in self.used_tokens

# Singleton instance
token_store = DemoTokenStore()
