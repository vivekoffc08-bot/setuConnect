import math
from typing import Any, Dict

from loguru import logger

from config.settings import get_settings


def get_usd_to_inr() -> float:
    return get_settings().pricing.usd_to_inr_rate


def calculate_llm_cost(input_tokens: int, cached_tokens: int, output_tokens: int) -> float:
    """
    Calculate LLM cost in USD based on token counts.
    Assumes GPT-5.6-luna (GPT-4o equivalent).
    Input: $2.50 / 1M tokens (Wait, user says $1.00 / 1M tokens?)
    User rules from past request:
    - LLM_INPUT_COST_PER_M = 1.00
    - LLM_CACHED_INPUT_COST_PER_M = 0.10
    - LLM_OUTPUT_COST_PER_M = 6.00
    """
    # Assuming standard rates specified in implementation plan
    input_cost_per_m = 1.00
    cached_cost_per_m = 0.10
    output_cost_per_m = 6.00

    input_cost = (input_tokens / 1_000_000) * input_cost_per_m
    cached_cost = (cached_tokens / 1_000_000) * cached_cost_per_m
    output_cost = (output_tokens / 1_000_000) * output_cost_per_m

    return input_cost + cached_cost + output_cost


def calculate_stt_cost(duration_seconds: float) -> float:
    """
    Calculate STT cost in INR based on duration.
    Sarvam STT: ₹30 per hour.
    """
    cost_per_hour = 30.0
    hours = duration_seconds / 3600.0
    return hours * cost_per_hour


def calculate_tts_cost(characters: int) -> float:
    """
    Calculate TTS cost in INR based on character count.
    Sarvam TTS: ₹30 per 10,000 characters.
    """
    cost_per_10k = 30.0
    # They charge proportionally per character based on the rate.
    # ₹30 per 10k means ₹0.003 per char.
    return (characters / 10000.0) * cost_per_10k


def calculate_call_cost(session_state) -> Dict[str, Any]:
    """
    Calculate full cost breakdown from a SessionState.
    Returns a dict with break_down list and total_cost_inr.
    """
    conversion_rate = get_usd_to_inr()
    breakdown = []
    total_cost_inr = 0.0

    # 1. LLM
    if (session_state.llm_input_tokens + session_state.llm_cached_tokens + session_state.llm_output_tokens) > 0:
        cost_usd = calculate_llm_cost(
            session_state.llm_input_tokens,
            session_state.llm_cached_tokens,
            session_state.llm_output_tokens,
        )
        cost_inr = cost_usd * conversion_rate
        total_cost_inr += cost_inr
        breakdown.append({
            "provider": "openai",
            "unit_type": "tokens",
            "input_quantity": session_state.llm_input_tokens,
            "cached_quantity": session_state.llm_cached_tokens,
            "output_quantity": session_state.llm_output_tokens,
            "rate_details": {
                "input_per_1m": 1.00,
                "cached_per_1m": 0.10,
                "output_per_1m": 6.00,
            },
            "cost_usd": cost_usd,
            "cost_inr": cost_inr,
        })

    # 2. STT
    if session_state.stt_billed_seconds > 0:
        cost_inr = calculate_stt_cost(session_state.stt_billed_seconds)
        total_cost_inr += cost_inr
        breakdown.append({
            "provider": "sarvam_stt",
            "unit_type": "seconds",
            "input_quantity": math.ceil(session_state.stt_billed_seconds),
            "output_quantity": 0,
            "cached_quantity": 0,
            "rate_details": {
                "inr_per_hour": 30.0,
            },
            "cost_usd": None,
            "cost_inr": cost_inr,
        })

    # 3. TTS
    if session_state.tts_billed_characters > 0:
        cost_inr = calculate_tts_cost(session_state.tts_billed_characters)
        total_cost_inr += cost_inr
        breakdown.append({
            "provider": "sarvam_tts",
            "unit_type": "characters",
            "input_quantity": session_state.tts_billed_characters,
            "output_quantity": 0,
            "cached_quantity": 0,
            "rate_details": {
                "inr_per_10k": 30.0,
            },
            "cost_usd": None,
            "cost_inr": cost_inr,
        })

    return {
        "breakdown": breakdown,
        "total_cost_inr": total_cost_inr,
    }
