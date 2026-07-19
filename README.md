# VoiceAI Agent

A production-ready voice AI agent system powered by LiveKit Agents and FastAPI.

## Features

- **Beautiful Real-time Dashboard**: Configure the agent and talk to it directly in the browser.
- **Pluggable Architecture**: Easily swap LLM, STT, and TTS providers.
- **Strict Prompt Enforcement**: The system prompt is passed to the LLM exactly as-is.
- **Post-Session Pipeline**: Automatic summaries and webhook delivery.
- **Phase 2 Ready**: Architecture supports SIP trunking without major refactors.

## Quick Start

1. Install dependencies:
   ```bash
   python -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

2. Configure environment:
   ```bash
   cp .env.example .env
   # Edit .env with your API keys (LiveKit, Sarvam, Deepgram)
   ```

3. Run the system:
   ```bash
   python run_local.py
   ```

4. Open the dashboard:
   Navigate to `http://localhost:8000` in your browser.

## Architecture

- `agent/`: Core LiveKit agent logic, providers, and session management.
- `api/`: FastAPI server for configuration and session endpoints.
- `frontend/`: Single-file HTML dashboard with LiveKit JS SDK.
- `sip/`: Placeholder for Phase 2 outbound calling logic.
