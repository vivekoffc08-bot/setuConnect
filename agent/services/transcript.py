"""
Transcript service — formats conversation transcripts.

Builds clean, structured transcripts from in-memory session data.
No external API calls — transcript is built from session events.
"""

from __future__ import annotations

from typing import List

from loguru import logger

from agent.core.session import TranscriptEntry


class TranscriptService:
    """
    Formats raw conversation turns into clean transcripts.

    Takes TranscriptEntry objects from the session manager
    and produces formatted output for webhook delivery,
    display, and summary generation.
    """

    @staticmethod
    def format_for_display(entries: List[TranscriptEntry]) -> str:
        """
        Format transcript entries for human-readable display.

        Args:
            entries: List of transcript entries.

        Returns:
            Formatted transcript string.
        """
        if not entries:
            return "No conversation recorded."

        lines = []
        for entry in entries:
            speaker_label = "Agent" if entry.speaker == "agent" else "User"
            lines.append(f"[{entry.timestamp}] {speaker_label}: {entry.text}")

        return "\n".join(lines)

    @staticmethod
    def format_for_summary(entries: List[TranscriptEntry]) -> str:
        """
        Format transcript entries for LLM summary generation.

        Produces a clean conversation format optimized for
        LLM comprehension and summarization.

        Args:
            entries: List of transcript entries.

        Returns:
            Formatted conversation string for LLM input.
        """
        if not entries:
            return "Empty conversation."

        lines = []
        for entry in entries:
            speaker = "Agent" if entry.speaker == "agent" else "User"
            lines.append(f"{speaker}: {entry.text}")

        return "\n".join(lines)

    @staticmethod
    def to_payload(entries: List[TranscriptEntry]) -> List[dict]:
        """
        Convert transcript entries to webhook payload format.

        Args:
            entries: List of transcript entries.

        Returns:
            List of dicts with speaker, text, timestamp fields.
        """
        return [entry.model_dump() for entry in entries]
