# VoiceAI System Design & Architecture

This document provides a comprehensive overview of the VoiceAI project's architecture, explaining how the different components (Python agent, LiveKit Server, Redis, and SIP Trunking) interact to provide a seamless voice AI experience.

## High-Level Architecture

The system is composed of two major halves:
1. **The Infrastructure Layer (Native Services)**: Handles real-time audio routing, WebRTC connections, and SIP telephony.
2. **The Intelligence Layer (Python Agent)**: Runs the AI logic, transcription (STT), text generation (LLM), and speech synthesis (TTS).

---

## 1. Infrastructure Layer (Systemd, Redis, LiveKit, SIP)

### How are they hosted?
The **LiveKit Media Server**, **Redis**, and the **LiveKit SIP Daemon** run as native `systemd` services (`livekit-server.service`, `livekit-sip.service`, `redis-server.service`) on this machine.

### Why are we using Redis?
Redis is a required dependency for the LiveKit Server.
- **State Management**: LiveKit uses Redis to track active "Rooms", "Participants", and ongoing sessions in real-time.
- **Signaling & Routing**: Redis handles the blazing-fast signaling needed for WebRTC. When the Python agent joins a room, Redis ensures the audio streams from the browser/phone are routed to the exact process running the Python agent.
- **Is it resource consuming?**: Redis is incredibly lightweight. For a single-node setup like this, it consumes very little RAM (often < 50MB) and almost zero CPU. It is extremely efficient.

### System Design of SIP Trunking & Outbound Calls
SIP (Session Initiation Protocol) is the standard for VoIP phone calls. LiveKit doesn't speak SIP natively—it speaks WebRTC. 
We use the native **LiveKit SIP Daemon** (`livekit-sip.service`) to bridge this gap:
1. **Initiation**: The Python API triggers an outbound call via `sip/outbound.py`.
2. **Exotel Trunk**: The SIP Daemon sends a SIP INVITE over the internet to the Exotel trunk.
3. **Bridging**: Exotel calls the user's mobile phone. Once picked up, Exotel streams RTP audio packets to our SIP Daemon.
4. **Translation**: The SIP Daemon translates the RTP phone audio into WebRTC audio and injects it into a LiveKit Room.
5. **Agent Connection**: The Python Voice Agent joins that exact LiveKit Room, completely unaware that it's talking to a phone rather than a web browser.

---

## 2. Intelligence Layer (Python Agent)

The Python codebase is strictly structured to separate configuration, core orchestration, and third-party integrations.

### `config/settings.py` (Central Configuration)
- **Why it's there**: It defines the schema and default values for the entire application using Pydantic. It automatically loads variables from the `.env` file.
- **How it helps**: Instead of doing `os.getenv("API_KEY")` everywhere and risking silent failures, `settings.py` validates that all required keys are present at startup. It provides type hints across the codebase (e.g., `settings.agent.silence_timeout`).

### `agent/providers/registry.py` (Dependency Injection)
- **Why it's there**: We support multiple STT, TTS, and LLM providers (Sarvam, Deepgram, OpenAI, etc.).
- **How it helps**: The registry acts as a factory. When the agent starts, instead of hardcoding `OpenAILLM()`, it asks the registry: "Give me the LLM provider defined in settings". This makes swapping models or adding new providers (like a local Ollama model) incredibly easy—you just add a new file to the providers folder and register it.

### `agent/core/agent.py` (The Orchestrator)
- **Why it's there**: This is the central nervous system of the AI. 
- **How it works**: It connects to the LiveKit room, sets up the STT->LLM->TTS pipeline, listens for events (like user transcription finishing, or silence timeouts), and triggers the AI to speak. It also manages the auto-hangup and silence disconnect features.

### `agent/core/pipeline.py` (The VAD/Turn-Taking Logic)
- **Why it's there**: It controls the exact millisecond timing of when the AI decides the user has finished speaking and it's time to reply.

---

## 2.5 Call Teardown & Billing Safety

When a call ends (from either side), the system performs a deterministic teardown sequence to ensure:
1. **Exotel billing stops immediately** — via SIP BYE signal
2. **All AI services stop** — STT, TTS, LLM pipelines are shut down
3. **No orphaned resources** — rooms, tasks, and session state are cleaned up

### SIP BYE Signaling Chain
```
User hangs up phone
  → Exotel sends SIP BYE to LiveKit SIP daemon (:5060)
  → SIP daemon disconnects participant from LiveKit room
  → Room fires "participant_disconnected" event
  → Agent calls _end_call() → delete_room() via LiveKit API
  → LiveKit SIP daemon confirms BYE back to Exotel
  → Exotel stops billing

Agent decides to hang up (goodbye/silence/timeout)
  → _end_call() calls delete_room() via LiveKit API
  → LiveKit SIP daemon sends SIP BYE to Exotel
  → Exotel stops billing immediately
```

### Resource Cleanup Guarantees
- **Idempotent teardown**: `_end_call()` can be called multiple times safely (first call wins, guarded by `_is_shutting_down`)
- **AgentSession.shutdown()**: Stops the STT→LLM→TTS pipeline, cancelling any in-flight API requests to Sarvam/OpenAI
- **SESSION_STORE cleanup**: Session entries are removed after post-session processing to prevent memory leaks
- **Background task cancellation**: All silence/goodbye/disconnect timers are cancelled before room deletion

### Verifying SIP Teardown
- Application logs tagged `[LIVEKIT EVENT: participant_disconnected]` show official SDK data including `participant.kind` (SIP vs browser) and `sip.callStatus`
- Application logs tagged `[LIVEKIT EVENT: room.disconnected]` show the official `DisconnectReason` (`ROOM_DELETED`, `CLIENT_INITIATED`, etc.)
- LiveKit SIP daemon logs at `/root/livekit/logs/sip.log` show the actual SIP signaling (BYE / 200 OK) when debug logging is enabled
- Exotel CDRs (Call Detail Records) in the Exotel dashboard show exact billing start/stop timestamps for cross-verification

---

## 3. Database Persistence, Webhooks & Security

The platform maintains state, integrates with external systems, and secures frontend access via a robust database and auth layer:

### Database Layer (`db/repository.py` & `db/connection.py`)
- **Connection Pool**: Uses `asyncpg` for high-performance, asynchronous connections to the OVH Cloud PostgreSQL database. 
- **Security**: Parameterized queries prevent SQL injection.
- **Persistence**: 
  - Call metadata (status, duration, summaries, sentiment) is persisted in the `calls` table.
  - Every utterance is appended incrementally to the `call_transcripts` table in real-time.
  - Failures to deliver webhooks are logged to `webhook_delivery_failures`.

### 3. Routing Layer (FastAPI)
The FastAPI application (`api/main.py`) exposes several critical endpoints:
- **`GET /demo.html`**: Serves the browser-based calling UI (validating the token).
- **`GET /api/tokens`**: Generates short-lived JWT tokens for LiveKit WebRTC access.
- **`POST /api/calls`**: **The Primary Integration API**.
  - **Purpose**: This is the unified entrypoint for integrations (n8n, Make.com, external CRMs) to trigger an outbound SIP telephone call.
  - **Functionality**: It accepts a destination number, prompt, and webhook URL. It responds immediately with the `call_id` and `session_id`, delegating the heavy lifting of the call to the background LiveKit worker. Once the call concludes, it dispatches the final transcript and cost breakdown to the provided webhook URL.
- **Webhooks**: Handles internal routing and external dispatching when a call completes (`agent/services/webhook.py`).
- **Event-Driven**: Delivers structured JSON payloads on specific events (e.g., `call_started`, `call_ended`).
- **Reliability**: Implements an exponential backoff retry mechanism (immediate, 30s, 5m) to handle transient network issues or unavailable endpoints.
- **Security**: Every webhook is signed using HMAC-SHA256, allowing the receiving end to verify the payload's authenticity.

### Frontend Security & Demo Link Gating (`api/main.py`)
- **Closed Root Access**: The main admin dashboard root path `/` is disabled and returns `404 Not Found` to prevent public access.
- **Token Gating**: Accessing `/demo.html?t=<JWT_TOKEN>` validates the signed token (30-min expiry) generated by `tools/generate_demo_link.py`.
- **Single-Use Enforcement**: The moment `/demo.html` is successfully loaded with a valid token, the token ID (jti) is permanently marked as used in `data/used_demo_tokens.txt` (via `api/services/demo_token_store.py`), preventing sharing or reloading.
- **WebRTC Gated UI**: If valid, the backend serves the original browser WebRTC calling interface (`index.html`) to allow live testing of LLM, STT, and TTS directly over WebRTC.

---

## Resource Consumption Overview

The overall architecture is highly optimized:
1. **LiveKit/Redis**: Very low overhead. WebRTC routing is written in Go and is highly concurrent.
2. **Python Agent**: The most CPU/Memory intensive part, especially the Silero VAD (Voice Activity Detection) model running locally. However, since all heavy lifting (LLM, STT, TTS) is offloaded to APIs (Sarvam, Deepgram, OpenAI), the local server only handles networking and lightweight audio processing.
