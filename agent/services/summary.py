"""
Summary service — generates conversation summaries using Sarvam LLM.

Uses Sarvam AI's LLM API (OpenAI-compatible chat completions endpoint)
to generate a concise summary and detect sentiment from the conversation
transcript. Falls back gracefully if Sarvam API is unavailable.
"""

from __future__ import annotations

from typing import List, Tuple

import httpx
from loguru import logger

from agent.core.session import TranscriptEntry
from agent.services.transcript import TranscriptService
from config.settings import Settings

# Summarization prompt — this is an internal system instruction,
# NOT the user's agent system prompt.
SUMMARY_PROMPT = """You are a conversation analysis assistant. Given the following conversation transcript between an AI agent and a user, provide:

1. A concise summary of the conversation (2-4 sentences)
2. The overall sentiment (exactly one of: positive, neutral, negative)

Format your response exactly as:
SUMMARY: <your summary here>
SENTIMENT: <positive|neutral|negative>

Conversation transcript:
{transcript}"""


class SummaryService:
    """
    Generates conversation summaries using Sarvam AI's LLM API.

    Falls back to a basic extractive summary if the API call fails.
    """

    def __init__(self, settings: Settings) -> None:
        """
        Initialize the summary service.

        Args:
            settings: Application settings with Sarvam API key and base URL.
        """
        self._settings = settings
        self._api_key = settings.keys.sarvam_api_key
        self._base_url = settings.keys.sarvam_api_base_url.rstrip("/")

    async def generate_summary(
        self, entries: List[TranscriptEntry]
    ) -> Tuple[str, str]:
        """
        Generate a summary and detect sentiment from transcript entries.

        Args:
            entries: List of conversation transcript entries.

        Returns:
            Tuple of (summary_text, sentiment).
        """
        if not entries:
            return "No conversation to summarize.", "neutral"

        transcript_text = TranscriptService.format_for_summary(entries)

        # Try Sarvam LLM API first
        if self._api_key:
            try:
                return await self._call_sarvam_llm(transcript_text)
            except Exception as exc:
                logger.warning("Sarvam summary API failed, using fallback: {}", exc)

        # Fallback: basic extractive summary
        return self._fallback_summary(entries), "neutral"

    async def _call_sarvam_llm(self, transcript_text: str) -> Tuple[str, str]:
        """
        Call Sarvam AI's LLM API for summary generation.

        Uses the OpenAI-compatible chat completions endpoint.

        Args:
            transcript_text: Formatted conversation text.

        Returns:
            Tuple of (summary, sentiment).
        """
        url = f"{self._base_url}/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "api-subscription-key": self._api_key or "",
        }
        payload = {
            "model": "sarvam-30b",
            "messages": [
                {
                    "role": "user",
                    "content": SUMMARY_PROMPT.format(transcript=transcript_text),
                }
            ],
            "temperature": 0.3,
            "max_tokens": 300,
        }

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            data = response.json()

        # Parse response
        content = data["choices"][0]["message"]["content"]
        return self._parse_summary_response(content)

    def _parse_summary_response(self, content: str) -> Tuple[str, str]:
        """
        Parse the LLM response into summary and sentiment.

        Args:
            content: Raw LLM response text.

        Returns:
            Tuple of (summary, sentiment).
        """
        summary = content
        sentiment = "neutral"

        lines = content.strip().split("\n")
        for line in lines:
            line_stripped = line.strip()
            if line_stripped.upper().startswith("SUMMARY:"):
                summary = line_stripped[len("SUMMARY:"):].strip()
            elif line_stripped.upper().startswith("SENTIMENT:"):
                raw_sentiment = line_stripped[len("SENTIMENT:"):].strip().lower()
                if raw_sentiment in ("positive", "neutral", "negative"):
                    sentiment = raw_sentiment

        return summary, sentiment

    @staticmethod
    def _fallback_summary(entries: List[TranscriptEntry]) -> str:
        """
        Generate a basic extractive summary from transcript entries.

        Used when the LLM API is unavailable.

        Args:
            entries: List of transcript entries.

        Returns:
            Basic summary string.
        """
        if not entries:
            return "No conversation recorded."

        turn_count = len(entries)
        agent_turns = [e for e in entries if e.speaker == "agent"]
        user_turns = [e for e in entries if e.speaker == "user"]

        summary_parts = [
            f"Conversation with {len(user_turns)} user messages "
            f"and {len(agent_turns)} agent responses.",
        ]

        # Add first user message as context
        if user_turns:
            first_msg = user_turns[0].text[:150]
            summary_parts.append(f"User started with: \"{first_msg}\"")

        # Add last agent message
        if agent_turns:
            last_msg = agent_turns[-1].text[:150]
            summary_parts.append(f"Agent concluded with: \"{last_msg}\"")

        return " ".join(summary_parts)
