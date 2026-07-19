"""
Test strict prompt enforcement validation.
"""

import pytest

from agent.prompts.loader import validate_prompt, PromptValidationError


def test_validate_prompt_success():
    valid = "You are a helpful AI assistant."
    assert validate_prompt(valid) == valid


def test_validate_prompt_empty():
    with pytest.raises(PromptValidationError, match="required"):
        validate_prompt("")


def test_validate_prompt_blank():
    with pytest.raises(PromptValidationError, match="blank"):
        validate_prompt("   \n  \t  ")


def test_validate_prompt_too_short():
    with pytest.raises(PromptValidationError, match="too short"):
        validate_prompt("hi there")


def test_validate_prompt_too_long():
    long_prompt = "a" * 10001
    with pytest.raises(PromptValidationError, match="too long"):
        validate_prompt(long_prompt)
