"""
Prompt loader — loads and validates system prompts.

Loads the system prompt from a file path (configurable via settings).
The prompt is used EXACTLY as provided — no templating, no modification.
This is a critical design constraint: the system prompt is the sole
instruction the agent follows.
"""

from __future__ import annotations

from pathlib import Path

from loguru import logger

from config.settings import Settings

# Default prompt used when file cannot be loaded
FALLBACK_PROMPT = (
    "You are a helpful and friendly AI voice assistant. "
    "Respond concisely and naturally. Keep responses to 1-3 sentences."
)

# Validation constraints
MIN_PROMPT_LENGTH = 10
MAX_PROMPT_LENGTH = 10000


class PromptValidationError(Exception):
    """Raised when a system prompt fails validation."""

    pass


def validate_prompt(prompt: str) -> str:
    """
    Validate a system prompt string.

    Rules:
        - Must not be empty
        - Must not be whitespace only
        - Must be at least 10 characters
        - Must be at most 10000 characters

    Args:
        prompt: The system prompt text to validate.

    Returns:
        The validated prompt string (unchanged).

    Raises:
        PromptValidationError: If the prompt fails any validation check.
    """
    if not prompt:
        raise PromptValidationError("System prompt is required")

    if not prompt.strip():
        raise PromptValidationError("System prompt cannot be blank")

    if len(prompt.strip()) < MIN_PROMPT_LENGTH:
        raise PromptValidationError(
            f"System prompt too short (minimum {MIN_PROMPT_LENGTH} characters)"
        )

    if len(prompt) > MAX_PROMPT_LENGTH:
        raise PromptValidationError(
            f"System prompt too long (maximum {MAX_PROMPT_LENGTH} characters)"
        )

    return prompt


def load_prompt_from_file(settings: Settings) -> str:
    """
    Load the default system prompt from the configured file path.

    Args:
        settings: Application settings with prompt file path.

    Returns:
        The system prompt string loaded from file.
    """
    prompt_path = Path(settings.agent.system_prompt_file)

    # Try relative to CWD first, then absolute
    if not prompt_path.is_absolute():
        prompt_path = Path.cwd() / prompt_path

    try:
        raw_prompt = prompt_path.read_text(encoding="utf-8")
        logger.info("Loaded default prompt from: {}", prompt_path)
        return raw_prompt
    except FileNotFoundError:
        logger.warning(
            "Prompt file not found: {} — using fallback prompt",
            prompt_path,
        )
        return FALLBACK_PROMPT
    except OSError as exc:
        logger.error(
            "Error reading prompt file: {} — {}",
            prompt_path,
            exc,
        )
        return FALLBACK_PROMPT


def load_prompt(settings: Settings) -> str:
    """
    Load and return the default system prompt.

    The prompt is loaded from file and returned AS-IS.
    No templating. No variable substitution. No modification.

    Args:
        settings: Application settings with prompt file path.

    Returns:
        The fully loaded system prompt string.
    """
    return load_prompt_from_file(settings)
