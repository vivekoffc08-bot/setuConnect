# VoiceAI Agent — Architecture & Fine-Tuning Reference

> This document maps every key file to its role in the system.
> Use it to quickly find what to change when fine-tuning the agent.

---

## 🚀 Quick Reference Table

| What you want to change | File to edit | Key parameters |
|---|---|---|
| **Start the agent** | `run_local.py` | `WorkerOptions`, prewarm, threads |
| **Agent behavior / greeting logic** | `agent/core/agent.py` | `entrypoint()`, `_wait_for_outbound_answer()`, `generate_reply()` |
| **Pipeline (STT→LLM→TTS wiring)** | `agent/core/pipeline.py` | `min_endpointing_delay`, `max_endpointing_delay`, `min_interruption_words` |
| **VAD (voice activity detection)** | `agent/providers/vad/silero.py` | `activation_threshold`, `min_silence_duration`, `min_speech_duration` |
| **System prompt / personality** | `agent/prompts/default.txt` | Plain text — the ENTIRE agent behavior |
| **LLM provider / model** | `.env` → `LLM_PROVIDER`, `LLM_MODEL` | Currently: `openai` / `gpt-5.4` |
| **STT provider / language** | `.env` → `STT_PROVIDER`, `STT_LANGUAGE` | Currently: `deepgram` / `en-IN` |
| **TTS provider / voice / speed** | `.env` → `TTS_PROVIDER`, `TTS_VOICE` | Currently: `sarvam` / `shreya` |
| **TURN server (WebRTC relay)** | `/root/livekit/config.yaml` | `turn:` section |
| **SIP trunking (phone calls)** | `/root/livekit/sip-config.yaml` | SIP port, RTP port range |
| **SIP trunk credentials (Exotel)** | `.env` → `EXOTEL_*` fields | Host, username, password, DID |
| **Session tracking** | `agent/core/session.py` | Transcript, duration, state |
| **Silence timeout (prompt time)** | `.env` → `SILENCE_TIMEOUT` | Default: `10` seconds |
| **Silence timeout (prompt text)** | `.env` → `SILENCE_PROMPT_MESSAGE` | LLM instructions for silence |
| **Silence disconnect (hangup)** | `.env` → `SILENCE_DISCONNECT_TIMEOUT` | Default: `50` seconds |
| **Auto-hangup (Goodbye)** | `.env` → `GOODBYE_GRACE_SECONDS`, `GOODBYE_PHRASES` | Default: `5.0` seconds grace |
| **API server** | `api/main.py`, `api/routes/` | FastAPI endpoints |
| **Database connection** | `db/connection.py` | `DATABASE_HOST`, `DATABASE_PORT`, `DATABASE_NAME` |
| **Database queries** | `db/repository.py` | Insert call, insert transcript, update call, log webhook |
| **Call trigger API** | `api/routes/call.py` | `POST /api/calls` with `CallTriggerRequest` |
| **Webhook delivery** | `agent/services/webhook.py` | Post-call webhook payload, retry backoff |
| **Summary generation** | `agent/services/summary.py` | Post-call AI summary |

---

## 📁 File-by-File Breakdown

### 1. Entry Point — `run_local.py`

**Purpose:** The main file you run to start the agent.

```bash
python run_local.py
```

**What it does:**
1. Loads `.env` configuration
2. Pre-loads the Silero VAD model (so first call is fast)
3. Starts the FastAPI REST API server in a background thread
4. Starts the LiveKit Agent worker (the voice agent)

**Key tunables:**
```python
# Line ~90-94
options = WorkerOptions(
    entrypoint_fnc=entrypoint,
    agent_name="voice-agent",
    prewarm_fnc=_prewarm_process,
    initialize_process_timeout=30.0,  # How long to wait for providers to load
    load_threshold=math.inf,          # Disable load-based rejection
    num_idle_processes=2,             # Idle worker processes (memory vs speed)
    job_executor_type=JobExecutorType.THREAD,  # THREAD = shares memory with FastAPI
)
```

---

### 2. Agent Orchestrator — `agent/core/agent.py`

**Purpose:** The brain of the agent. Handles the full lifecycle:
connect → greet → converse → shutdown.

**Key flow (in `entrypoint()`):**
1. Connect to LiveKit room
2. Parse job metadata (system prompt, provider overrides)
3. Load system prompt (from metadata or `default.txt`)
4. Build pipeline (STT + LLM + TTS + VAD)
5. Create `Agent(instructions=system_prompt)`
6. Start the `AgentSession`
7. For outbound calls: wait for SIP answer
8. Call `generate_reply()` — agent speaks first
9. Start silence monitoring
10. Wait for disconnect

**Fine-tuning the greeting:**
- Line ~161: `await self._agent_session.generate_reply()` — this is what triggers the agent's first utterance
- The greeting content comes entirely from the **system prompt** (e.g., "Hello Aakash, this is Eva...")
- For outbound calls, there's a stabilization delay before greeting to let the audio channel settle

**Silence timeout (Prompting):**
- Configured via `SILENCE_TIMEOUT` in `.env` (default: 10 seconds)
- When user is silent for this duration, agent gently prompts them
- Does NOT fire if the agent has already said "goodbye"

**Silence Disconnect (Hangup):**
- Configured via `SILENCE_DISCONNECT_TIMEOUT` in `.env` (default: 50 seconds)
- Hard cutoff if the user picks up the call but says absolutely nothing
- Timer is cancelled the moment the user says their first word

**Auto-Hangup on Goodbye:**
- Configured via `GOODBYE_PHRASES` and `GOODBYE_GRACE_SECONDS`
- The agent constantly monitors speech (its own and the user's) for goodbye phrases
- When detected, a grace timer (default 5s) begins
- If the user doesn't say anything new during the grace period, the agent hangs up by disconnecting the LiveKit room (which also terminates SIP calls)

**Call Teardown & Resource Cleanup (`_end_call()`):**
- The `_end_call()` method is the central teardown function, responsible for stopping ALL services when a call ends
- It is **idempotent** — safe to call multiple times (only the first call executes, guarded by `_is_shutting_down` flag)
- Teardown order:
  1. Cancel all background tasks (silence timer, goodbye timer, disconnect timer)
  2. Delete LiveKit room via `delete_room()` API — this triggers the LiveKit SIP daemon to send **SIP BYE** to Exotel, immediately stopping billing
  3. Shutdown `AgentSession` via `.shutdown()` — this stops the STT (Sarvam), TTS (Sarvam), and LLM (OpenAI) pipelines immediately
  4. Log a usage snapshot showing exact token/second/character counts at teardown time

**How Exotel SIP billing stops (and which files handle it):**
- **Connecting to Exotel (Telephony):** The code that initiates the SIP call and connects to Exotel is located in `sip/outbound.py`. Specifically, the `OutboundDialer.dial()` method calls `await lk.sip.create_sip_participant()` to dial the Exotel SIP trunk.
- **Receiving the BYE signal (User Hangs Up):** When the user hangs up, Exotel sends a SIP BYE. The LiveKit SIP daemon translates this to a `participant_disconnected` event. The code that *receives* and reacts to this event is in `agent/core/agent.py`, inside the `on_participant_disconnected()` handler.
- **Sending the BYE signal (Agent Hangs Up):** When the AI agent decides to hang up, we must send a BYE to Exotel. The code that does this is in `agent/core/agent.py`, inside the `_end_call()` method. It calls `await self._api.room.delete_room()`, which forces the LiveKit SIP daemon to send the SIP BYE to Exotel, immediately stopping billing.
- The room's `empty_timeout=30` acts as a safety net, but the explicit `delete_room()` call ensures instant teardown.

**Post-Session Pipeline (`_post_session_pipeline()`):**
- Also idempotent — runs only once per session (guarded by `_post_session_done` flag)
- Triggered by the room `disconnected` event after teardown
- Generates AI summary, delivers webhook, updates DB, then cleans up `SESSION_STORE`
- `SESSION_STORE` entries are removed after post-session to prevent memory leaks

**Production Debugging — Official LiveKit SDK Events:**
- `participant_disconnected` event logs: `participant.identity`, `participant.kind` (SIP vs browser), `participant.sid`, `participant.attributes` (including `sip.callStatus`), `participant.disconnect_reason`
- `room.disconnected` event logs: `DisconnectReason` enum (`CLIENT_INITIATED`, `ROOM_DELETED`, `SERVER_SHUTDOWN`, `SIP_TRUNK_FAILURE`, etc.)
- `delete_room()` API logs: The full response from LiveKit Room Service API
- All logs are tagged with source attribution (e.g., "source: LiveKit SDK participant.kind")

**Enabling LiveKit SIP Debug Logs:**
To capture actual SIP signaling (INVITE, BYE, 200 OK) in the LiveKit SIP daemon logs:
1. Edit `/root/livekit/sip-config.yaml` and add:
   ```yaml
   logging:
     level: debug
   ```
2. Restart: `systemctl restart livekit-sip`
3. View: `tail -f /root/livekit/logs/sip.log` — look for `BYE`, `200 OK`, and `INVITE` messages

**SIP Packet Capture (PCAP) without code changes:**
```bash
# Capture SIP signaling on port 5060 (TCP+UDP)
tcpdump -i any -w /tmp/sip_capture.pcap -s 0 port 5060

# Or use tshark for real-time decoded output
tshark -i any -f "port 5060" -Y sip

# Then open /tmp/sip_capture.pcap in Wireshark for analysis
```

---

### 3. Pipeline Builder — `agent/core/pipeline.py`

**Purpose:** Wires together STT → LLM → TTS → VAD into an `AgentSession`.

**Starting and Stopping the AI Pipeline (Polling & Listening):**
- **Where we START listening:** The logic to start polling/listening to Sarvam and OpenAI is in `agent/core/agent.py`. Specifically, inside `run()`, we call `await self._agent_session.start(ctx.room, participant)`. This single call tells the LiveKit SDK to start piping audio from the room into the STT provider, piping STT text into the LLM, and piping LLM text into the TTS provider. The pipeline structure itself is defined here in `agent/core/pipeline.py`.
- **Where we STOP listening:** The logic to stop these services is also in `agent/core/agent.py`, inside the `_end_call()` method. When the call ends, we call `await self._agent_session.shutdown()` which gracefully stops all active STT, TTS, and LLM polling threads instantly to prevent phantom billing.

**Key tunables (in `build()`):**
```python
session = AgentSession(
    stt=stt,
    llm=llm,
    tts=tts,
    vad=vad,
    min_endpointing_delay=0.5,   # Wait at least 500ms of silence before responding
    max_endpointing_delay=1.2,   # Wait up to 1.2s if user might still be talking
    min_interruption_words=3,    # User needs 3+ words to interrupt agent
    resume_false_interruption=True,  # Resume speaking if interruption was noise
)
```

**What the endpointing delays control:**
- `min_endpointing_delay` → The MINIMUM silence after user stops talking before the agent starts responding. Lower = more aggressive/jumpy. Higher = more patient.
- `max_endpointing_delay` → The MAXIMUM the agent will wait. After this much silence, it WILL respond even if unsure the user finished.
- **Recommended ranges:** min: 0.3–0.8, max: 0.8–2.0

---

### 4. VAD Configuration — `agent/providers/vad/silero.py`

**Purpose:** Voice Activity Detection — detects when the user starts/stops speaking.

**Key tunables:**
```python
silero.VAD.load(
    activation_threshold=0.5,   # How confident VAD must be that speech is happening
    min_silence_duration=0.4,   # How long silence must last before declaring "user stopped"
    min_speech_duration=0.15,   # Minimum speech length to count (filters noise)
)
```

**Tuning guide:**
| Parameter | Lower = | Higher = |
|---|---|---|
| `activation_threshold` | More sensitive (picks up whispers, but also noise) | Less sensitive (needs louder speech) |
| `min_silence_duration` | Faster turn-taking (but may cut user off) | Slower turn-taking (user can pause naturally) |
| `min_speech_duration` | Detects short utterances (but also noise) | Filters noise better (but may miss "yes"/"no") |

**Recommended ranges:**
- `activation_threshold`: 0.3–0.7 (default 0.5)
- `min_silence_duration`: 0.2–0.8 (default 0.4)
- `min_speech_duration`: 0.05–0.3 (default 0.15)

---

### 5. System Prompt — `agent/prompts/default.txt`

**Purpose:** The ENTIRE personality and behavior of the agent. This file is passed to the LLM as-is. No templating, no modification.

**Current agent:** Eva, a payment follow-up assistant from Strategic ERP.

**To change the agent's behavior:**
- Edit this file directly
- Or pass a custom `system_prompt` via the API when starting a session

**Important:** The prompt controls:
- What the agent says first (Opening Script)
- How the agent responds to different user inputs
- The agent's tone and personality
- What topics the agent will/won't discuss

---

### 6. Provider Files — `agent/providers/`

Each provider is a small factory file that creates a LiveKit plugin instance.

#### LLM Providers (`agent/providers/llm/`)
| File | Provider | Models |
|---|---|---|
| `openai_llm.py` | OpenAI | gpt-4o, gpt-4o-mini, gpt-4-turbo |
| `sarvam_llm.py` | Sarvam AI | sarvam-30b, sarvam-105b |
| `anthropic.py` | Anthropic | claude-3.5 |
| `groq.py` | Groq | llama, mixtral |
| `gemini.py` | Google Gemini | gemini-pro |
| `ollama.py` | Ollama (local) | any local model |

#### STT Providers (`agent/providers/stt/`)
| File | Provider | Notes |
|---|---|---|
| `deepgram.py` | Deepgram (PRIMARY) | Nova-2 model, excellent for Indian English |
| `assemblyai.py` | AssemblyAI | Alternative |
| `google.py` | Google Cloud | Alternative |
| `whisper.py` | OpenAI Whisper | Alternative |
| `azure.py` | Azure Speech | Alternative |

#### TTS Providers (`agent/providers/tts/`)
| File | Provider | Notes |
|---|---|---|
| `sarvam.py` | Sarvam AI (PRIMARY) | bulbul:v3 model, Indian voices |
| `elevenlabs.py` | ElevenLabs | High quality, many voices |
| `openai_tts.py` | OpenAI TTS | Alternative |
| `cartesia.py` | Cartesia | Alternative |
| `azure.py` | Azure Speech | Alternative |
| `google.py` | Google Cloud | Alternative |

**To switch providers:** 
*Note: Provider overrides from the frontend are intentionally disabled for security and consistency.*
To change the active provider or model, you MUST change the following in `.env`:
- `LLM_PROVIDER` (e.g., `openai`) and `LLM_MODEL` (e.g., `gpt-4o-mini`)
- `STT_PROVIDER` (e.g., `deepgram`) and `STT_LANGUAGE` (e.g., `en-IN`)
- `TTS_PROVIDER` (e.g., `sarvam`) and `TTS_VOICE` (e.g., `shreya`)
Then restart the backend.

---

### 7. Settings — `config/settings.py` + `.env`

**Purpose:** All configuration is centralized here. Settings are loaded from `.env` environment variables.

**Key `.env` variables:**

```bash
# LiveKit
LIVEKIT_URL=ws://127.0.0.1:7880
LIVEKIT_PUBLIC_URL=wss://ai1.strategicerpcloud.com/livekit-ws/

# Providers (which to use)
LLM_PROVIDER=openai
LLM_MODEL=gpt-5.4
STT_PROVIDER=deepgram
TTS_PROVIDER=sarvam
TTS_VOICE=shreya

# Agent behavior
SILENCE_TIMEOUT=10          # Seconds before re-prompting silent user
MAX_SESSION_DURATION=600    # Max call length (seconds)

# API keys
SARVAM_API_KEY=...
DEEPGRAM_API_KEY=...
OPENAI_API_KEY=...
```

---

### 8. LiveKit Server Config — `/root/livekit/config.yaml`

**Purpose:** Configures the LiveKit media server itself (not the agent).

**Key sections:**
```yaml
port: 7880                    # WebSocket port for agent connection

rtc:
  tcp_port: 7881              # TCP fallback for media
  port_range_start: 50000     # UDP port range for media
  port_range_end: 60000
  node_ip: 45.194.46.165      # Public IP of this server
  use_external_ip: true

turn:
  enabled: true               # TURN relay for browsers behind NAT
  domain: ai1.strategicerpcloud.com
  tls_port: 5349              # TURN over TLS
  cert_file: /etc/letsencrypt/live/ai1.strategicerpcloud.com/fullchain.pem
  key_file: /etc/letsencrypt/live/ai1.strategicerpcloud.com/privkey.pem
```

**When to change:**
- If you change the server IP → update `node_ip`
- If you change the domain → update `turn.domain` and cert paths
- If media quality is poor → check port range is open in firewall (50000-60000 UDP)

---

### 9. SIP Config — `/root/livekit/sip-config.yaml`

**Purpose:** Configures LiveKit's SIP daemon for phone calls via Exotel.

```yaml
sip_port: 5060          # Standard SIP signaling port
rtp_port: 10000-20000   # RTP media port range for phone calls
use_external_ip: true   # Use public IP in SDP
```

**SIP credentials (in `.env`):**
```bash
EXOTEL_SIP_HOST=edge.in.exotel.com
EXOTEL_SIP_USERNAME=trmum149d61369aa68cea6781a6o
EXOTEL_DID_NUMBER=02263082356
SIP_OUTBOUND_TRUNK_ID=ST_BSVaAssQm3uR
```

**How to fine-tune SIP & Outbound:**
- **File:** `sip/outbound.py`
- **What to change:** To change the number being called or metadata sent, modify the `sip.CreateSIPParticipantRequest` in `create_outbound_call()`.
- **Tuning Exotel:** Adjust Exotel configurations (like caller ID or DID routing) directly in the Exotel Dashboard, not in code. Ensure `rtp_port` ranges are open in your server firewall.

---

### 10. Redis & Systemd Infrastructure

**Purpose:** The underlying infrastructure powering LiveKit.
- **Systemd:** Runs `livekit-server`, `livekit-sip`, and `redis-server` directly on the machine.
- **Redis:** Manages real-time room states, signaling, and message passing for WebRTC.

**How to fine-tune Redis & LiveKit:**
- **Files:** `/etc/systemd/system/livekit-server.service` or `/etc/redis/redis.conf`.
- **Tuning Redis:** Redis requires almost zero tuning for this scale. If you run out of memory, check your server's RAM. You can limit Redis memory via `redis.conf` if needed (`maxmemory 256mb`, `maxmemory-policy allkeys-lru`).
- **Tuning Systemd:** Use `systemctl edit <service_name>` to override memory or CPU limits if they are starving the machine (`MemoryMax=`, `CPUQuota=`).

---

### 11. Other Important Files
`
| File | Purpose |
|---|---|
| `agent/core/session.py` | Tracks per-session state: transcript, timing, status |
| `agent/prompts/loader.py` | Loads system prompt from file, validates length |
| `agent/services/summary.py` | Generates AI summary after call ends |
| `agent/services/webhook.py` | Delivers post-call data to webhook URL |
| `agent/utils/logger.py` | Logging setup (loguru) |
| `agent/utils/helpers.py` | Utility functions |
| `api/main.py` | FastAPI server (REST endpoints) |
| `frontend/index.html` | Browser-based calling UI |
| `sip/outbound.py` | Outbound SIP call initiation |
| `sip/setup_trunk.py` | SIP trunk setup script |

---

## 🔧 Common Fine-Tuning Scenarios

### "Agent responds too fast / cuts me off"
1. **Increase** `min_silence_duration` in `agent/providers/vad/silero.py` (e.g., 0.4 → 0.6)
2. **Increase** `min_endpointing_delay` in `agent/core/pipeline.py` (e.g., 0.5 → 0.7)

### "Agent takes too long to respond"
1. **Decrease** `min_silence_duration` in `agent/providers/vad/silero.py` (e.g., 0.4 → 0.25)
2. **Decrease** `min_endpointing_delay` in `agent/core/pipeline.py` (e.g., 0.5 → 0.3)

### "Agent doesn't hear soft speech"
1. **Lower** `activation_threshold` in `agent/providers/vad/silero.py` (e.g., 0.5 → 0.35)

### "Agent picks up too much background noise"
1. **Raise** `activation_threshold` in `agent/providers/vad/silero.py` (e.g., 0.5 → 0.65)
2. **Raise** `min_speech_duration` (e.g., 0.15 → 0.25)

### "Agent speaks too fast / too slow"
1. Change `TTS_VOICE` in `.env` (different voices have different natural speeds)
2. Adjust `TTS_SPEED` in `.env` if the TTS provider supports it


## "Change pace and speed if too low or too fast 
1. Change `Pace` in `config/settings.py`
2. Change `Speed` in `config/settings.py`

### "Agent's greeting takes too long to start"
1. Ensure `_prewarm_process` is loading the VAD model (check `run_local.py`)
2. Check if TTS provider has high latency (try switching to a faster one)

### "Change what the agent says"
1. Edit `agent/prompts/default.txt` — this is the agent's entire personality

### "Switch to a different LLM/STT/TTS"
1. Change the provider name in `.env` (e.g., `LLM_PROVIDER=sarvam`)
2. Update the model name too (e.g., `LLM_MODEL=sarvam-30b`)
3. Make sure the API key for that provider is set in `.env`

---

## 🔌 API Routes & Integrations

The VoiceAI platform exposes several endpoints to allow external integrations (like n8n or Centiloquy) to trigger calls, and gates client-side access using single-use JWTs.

### 1. Root Route Closed (`/`)
**Purpose:** Prevents unauthorized public access to the admin dashboard.
**Behavior:** Accessing `https://ai1.strategicerpcloud.com/voiceai/` directly returns `404 Not Found`.

### 2. Gated Demo Access (`GET /demo.html`)
**Purpose:** Serves the original WebRTC browser-calling dashboard to users dynamically only if they provide a valid, unused demo link token.
**How to use:** Requires the `t` query parameter containing a JWT token generated by `tools/generate_demo_link.py`.
**Single-Use:** Once the browser successfully loads `/demo.html`, the token is immediately marked as used in the `used_demo_tokens.txt` store. Refreshing or sharing the link will result in a `403 Forbidden` error.

### 3. Server-to-Server Integration API (`POST /api/calls`)
**File:** `api/routes/call.py`
**Purpose:** Main outbound Exotel dialing API designed for Centiloquy, n8n, Make.com, or any CRM integration.
**Endpoint URL:** `https://ai1.strategicerpcloud.com/voiceai/api/calls` (or `http://localhost:7218/api/calls` if testing locally)
**HTTP Method:** `POST`
**How to use:** Send a POST request to trigger an outbound call and receive the `call_id` and `session_id` immediately. The webhook will fire when the call finishes. Both browser calling and Exotel calling follow the exact same logical pipeline and hit the exact same webhook payload format upon completion.
**Required JSON Body:**
```json
{
  "number": "+919876543210",
  "prompt": "You are a customer assistant...",
  "agent_id": "demo-agent-123",
  "webhook_url": "https://your-backend.com/webhook"
}
```
**Response JSON:**
```json
{
  "call_id": "uuid-here",
  "session_id": "uuid-here",
  "phone_number": "+919876543210",
  "agent_id": "demo-agent-123",
  "system_prompt": "You are a customer assistant...",
  "status": "dialing"
}
```

---

## 🔄 Current Pipeline Flow

```
Browser/Phone → LiveKit Room → Agent connects
                                    ↓
                              VAD (Silero) detects speech
                                    ↓
                              STT (Deepgram Nova-2) transcribes
                                    ↓
                              LLM (OpenAI GPT-5.4) generates response
                                    ↓
                              TTS (Sarvam bulbul:v3, voice=shreya) speaks
                                    ↓
                              Audio sent back to Browser/Phone
```

### Unified AI Flow Breakdown

The architecture is designed so that the AI logic is entirely decoupled from the telephone network. Whether a user connects via WebRTC in the browser or via Exotel SIP, the system processes it identically.

#### Flow 1: WebRTC Browser Calling
1. **Initiation (`api/routes/session.py`)**: The browser requests `GET /api/tokens` to get an authentication token.
2. **Audio Connection**: The browser connects its microphone/speaker directly to the LiveKit Room.
3. **Agent Dispatch (`agent/core/agent.py`)**: The LiveKit worker detects a new participant and runs the conversation pipeline.
4. **Completion (`agent/core/agent.py`)**: The user closes the tab. The `_post_session_pipeline()` triggers, updating the DB, logging costs, and delivering the webhook.

#### Flow 2: Exotel SIP Calling (n8n API)
1. **Initiation (`api/routes/call.py`)**: An external system (n8n) hits `POST /api/calls` with a phone number. The API returns initialization data immediately.
2. **Audio Connection (`sip/outbound.py`)**: The system tells the LiveKit SIP Daemon to dial Exotel. Exotel answers, and LiveKit pipes the Exotel audio into a new LiveKit Room.
3. **Agent Dispatch (`agent/core/agent.py`)**: The LiveKit worker detects the SIP participant in the room and runs the exact same conversation pipeline as Flow 1.
4. **Completion (`agent/core/agent.py`)**: The user hangs up their phone. The SIP daemon leaves the room, triggering the exact same `_post_session_pipeline()` as Flow 1, delivering the final webhook.
---

## 🗄️ Database Tables Guide & Architecture

The system tracks all call lifecycles, transcripts, webhooks, and cost breakdown asynchronously without blocking the main agent call flow.
All DB updates are done via `db.repository.CallRepository`, which uses `execute_in_main_loop` to safely offload execution from the LiveKit thread back to the main FastAPI `asyncpg` pool.

### 1. `calls` Table
**Purpose:** Stores high-level session data for every initiated call.
- **`id` (UUID)**: Generated dynamically by `uuid.uuid4()` inside `AgentSession` upon room connection. This exact UUID acts as both `session_id` and `call_id`.
- **`phone_number` / `agent_id` / `webhook_url`**: Passed at initialization through Job Metadata (via either `generate_demo_link.py` JWT payload or `POST /api/calls` JSON body).
- **`status`**: Transitions from `dialing` → `active` → `completed` (or `failed`/`agent_disconnected`).
- **`duration_seconds`**: Calculated inside `AgentSession` tracking when the agent started vs shut down.
- **`total_cost_inr`**: Decimal calculated during the post-session pipeline (see Cost Tracking below).

### 2. `call_transcripts` Table
**Purpose:** Incremental real-time tracking of speech for summarization and auditing.
- Inserted dynamically inside `_setup_event_handlers()` in `agent.py`.
- **User Speech**: Triggered by LiveKit's `user_input_transcribed` event (Deepgram/Sarvam STT).
- **Agent Speech**: Triggered by LiveKit's `conversation_item_added` event for the assistant role.

### 3. `call_cost_breakdown` Table
**Purpose:** Exact, exact billing cost for LLM, STT, and TTS.
- Values are extracted from `session.on("metrics_collected")` which emits hardware metrics generated purely by the LiveKit LLM, STT, and TTS plugins. **None of this data is hardcoded or estimated; it is exact usage from the service APIs.**
- Costs are mathematically computed in `agent/services/cost.py` using standard rates stored in `config/settings.py` (`PRICING_USD_TO_INR_RATE=83.5` loaded from `.env`).

---

## 📤 Webhook Data Delivery Guide

The system delivers post-call and mid-call webhooks via `agent/services/webhook.py`. The delivery utilizes exponential backoff with up to 4 retries.

### Webhook URL Source
The `webhook_url` is provided to the agent via **Job Metadata**:
1. If testing via the Web UI (`/demo.html?t=...`), the URL is embedded inside the JWT token (generated using `python3 tools/generate_demo_link.py --webhook https://your-server.com/webhook`).
2. If testing via the REST API (`POST /api/calls`), the URL is passed in the JSON body.

### Webhook JSON Payload Schema

When a call completes, a `call_ended` webhook is fired containing **exact real-world data** computed during the call session. None of these fields are hallucinated.

```json
{
  "event_type": "call_ended",
  "call_id": "bd8ab192-e27c-418b-8baf-fbd9311afd09",
  "payload": {
    "session_id": "bd8ab192-e27c-418b-8baf-fbd9311afd09", // Same as Call ID
    "status": "completed", // Extracted from session lifecycle manager
    "phone_number": "+8169140212", // Passed in via API request or demo token
    "system_prompt": "You are Eva...", // Base prompt used for the LLM
    "duration_seconds": 60, // Tracked programmatically between connect and disconnect
    "ended_at": "2026-07-16T05:00:00Z",
    
    // Extracted from Sarvam LLM via agent.services.summary
    "summary": "The customer wanted to buy a property...", 
    "sentiment": "positive",
    
    // Raw and formatted conversation arrays
    "transcript": [
      {
        "speaker": "agent",
        "text": "Hello, how can I help?",
        "timestamp": "2026-07-16T05:00:05Z"
      }
    ],
    "concise_transcript": [
      "Agent: Hello, how can I help?",
      "User: I need support."
    ],
    
    // Mathematical cost metrics derived from LiveKit hardware events
    "total_cost_inr": 2.436,
    "cost_breakdown": [
      {
        "provider": "openai",
        "unit_type": "tokens",
        "input_quantity": 10000, // Metrics collected from LLM Stream
        "cached_quantity": 0,
        "output_quantity": 1000,
        "cost_inr": 1.336, // Exact math using usd_to_inr_rate
        "rate_details": {
          "input_per_1m": 1.0,
          "cached_per_1m": 0.1,
          "output_per_1m": 6.0
        }
      },
      {
        "provider": "sarvam_stt",
        "unit_type": "seconds",
        "input_quantity": 60, // Exact audio duration from LiveKit RTC
        "cost_inr": 0.5,
        "rate_details": {
          "inr_per_hour": 30.0
        }
      },
      {
        "provider": "sarvam_tts",
        "unit_type": "characters",
        "input_quantity": 200, // Exact text char count sent to Sarvam TTS
        "cost_inr": 0.6,
        "rate_details": {
          "inr_per_10k": 30.0
        }
      }
    ]
  },
  "timestamp": "2026-07-16T05:00:00.000Z",
  "signature": "sha256=abc123def456..." // Computed using WEBHOOK_SECRET for secure validation
}
```
