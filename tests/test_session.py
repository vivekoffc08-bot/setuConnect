"""
Test session manager logic.
"""

from agent.core.session import SessionManager


def test_session_manager_init():
    mgr = SessionManager(
        llm_provider="sarvam",
        stt_provider="deepgram",
        system_prompt="You are an AI.",
    )
    assert mgr.session_id is not None
    assert mgr.state.status == "active"
    assert mgr.state.llm_provider == "sarvam"


def test_session_manager_add_speech():
    mgr = SessionManager()
    mgr.add_user_speech("Hello")
    mgr.add_agent_speech("Hi there")
    
    assert len(mgr.transcript) == 2
    assert mgr.transcript[0].speaker == "user"
    assert mgr.transcript[0].text == "Hello"
    assert mgr.transcript[1].speaker == "agent"
    assert mgr.transcript[1].text == "Hi there"
    assert mgr.state.turn_count == 1


def test_session_manager_end():
    mgr = SessionManager()
    state = mgr.end_session("completed")
    
    assert state.status == "completed"
    assert state.ended_at is not None
    assert mgr.duration_seconds >= 0
