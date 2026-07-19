import math
import pytest
from pydantic import BaseModel
from unittest.mock import patch

from agent.services.cost import calculate_llm_cost, calculate_stt_cost, calculate_tts_cost, calculate_call_cost

# Define a mock for testing to match what SessionManager state holds
class MockSessionState(BaseModel):
    llm_input_tokens: int = 0
    llm_cached_tokens: int = 0
    llm_output_tokens: int = 0
    stt_billed_seconds: float = 0.0
    tts_billed_characters: int = 0


def test_calculate_llm_cost():
    # 1.00 for input (1M), 0.10 for cached (1M), 6.00 for output (1M)
    assert calculate_llm_cost(1_000_000, 0, 0) == 1.00
    assert calculate_llm_cost(0, 1_000_000, 0) == 0.10
    assert calculate_llm_cost(0, 0, 1_000_000) == 6.00
    
    cost = calculate_llm_cost(500_000, 200_000, 10_000)
    # 0.5 + 0.02 + 0.06 = 0.58
    assert math.isclose(cost, 0.58)


def test_calculate_stt_cost():
    # Sarvam STT is 30 INR per hour (3600 seconds)
    # 3600 seconds = 30 INR
    assert calculate_stt_cost(3600) == 30.0
    
    # 1 second = 30 / 3600 = 0.008333...
    assert math.isclose(calculate_stt_cost(1), 0.008333333333333333)


def test_calculate_tts_cost():
    # Sarvam TTS is 30 INR per 10k chars
    assert calculate_tts_cost(10_000) == 30.0
    
    # 1 char = 0.003 INR
    assert math.isclose(calculate_tts_cost(1), 0.003)


@patch("agent.services.cost.get_usd_to_inr")
def test_calculate_call_cost(mock_get_rate):
    mock_get_rate.return_value = 83.5
    
    state = MockSessionState(
        llm_input_tokens=10_000,
        llm_cached_tokens=0,
        llm_output_tokens=1_000,
        stt_billed_seconds=60,
        tts_billed_characters=200
    )
    
    result = calculate_call_cost(state)
    
    # Expected LLM Cost: 10k * (1/1M) + 1k * (6/1M) = 0.01 + 0.006 = 0.016 USD
    # 0.016 USD * 83.5 = 1.336 INR
    # Expected STT Cost: 60 sec * (30/3600) = 0.5 INR
    # Expected TTS Cost: 200 chars * (30/10k) = 0.6 INR
    # Total = 1.336 + 0.5 + 0.6 = 2.436 INR
    
    assert math.isclose(result["total_cost_inr"], 2.436)
    
    breakdown = result["breakdown"]
    assert len(breakdown) == 3
    
    llm_item = next(i for i in breakdown if i["provider"] == "openai")
    assert math.isclose(llm_item["cost_inr"], 1.336)
    
    stt_item = next(i for i in breakdown if i["provider"] == "sarvam_stt")
    assert math.isclose(stt_item["cost_inr"], 0.5)
    
    tts_item = next(i for i in breakdown if i["provider"] == "sarvam_tts")
    assert math.isclose(tts_item["cost_inr"], 0.6)
