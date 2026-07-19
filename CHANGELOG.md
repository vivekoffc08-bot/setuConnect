# 📋 VoiceAI Deployment — Change Log & Instructions

> **Server**: `ai1.strategicerpcloud.com` (`45.194.46.165`)
> **Service Owner**: Vivek
> **Last Updated**: 23 June 2026

---

## 🔄 Change Log

### 19 July 2026 — Graceful Call Teardown & Production Debugging

#### What Changed

1. **Graceful Call Teardown (`agent/core/agent.py`)**
   - Added **idempotent `_end_call()`** with shutdown guard (`_is_shutting_down` flag) — prevents double teardown when multiple disconnect signals fire simultaneously.
   - `_end_call()` now performs full 4-step cleanup: cancel background tasks → delete LiveKit room (sends SIP BYE to Exotel) → shutdown AgentSession (stops STT/TTS/LLM) → log usage snapshot.
   - **`AgentSession.shutdown()`** is now called explicitly on every call end, ensuring Sarvam STT, Sarvam TTS, and OpenAI LLM pipelines stop immediately instead of lingering.
   - Added **idempotent `_post_session_pipeline()`** with `_post_session_done` flag — prevents duplicate summary generation and webhook delivery.
   - **SESSION_STORE cleanup** — session entries are now removed after post-session processing to prevent memory leaks from accumulating sessions.

2. **Production Debugging with Official LiveKit SDK Events**
   - `participant_disconnected` handler now logs full official SDK data: `participant.identity`, `participant.kind` (SIP=phone, STANDARD=browser), `participant.sid`, `participant.attributes` (including `sip.callStatus`), `participant.disconnect_reason`.
   - `room.disconnected` handler now captures and logs the official `DisconnectReason` enum from `livekit.rtc.DisconnectReason` (CLIENT_INITIATED, ROOM_DELETED, SERVER_SHUTDOWN, SIP_TRUNK_FAILURE, etc.).
   - `delete_room()` API response is now captured and logged with source attribution.
   - All logs tagged with source (e.g., "source: LiveKit SDK participant.kind") to distinguish SDK data from application logic.

3. **Usage Proof Logging**
   - On every call teardown, a usage snapshot is logged showing exact LLM token counts, STT billed seconds, and TTS billed characters — all sourced from LiveKit `metrics_collected` events.
   - Timestamps are logged for each teardown step (room deletion, AgentSession shutdown) for billing verification against Exotel CDRs.

4. **Metrics Tracking Fix (`agent/core/session.py`)**
   - Added missing `add_llm_metrics()`, `add_stt_metrics()`, and `add_tts_metrics()` methods to `SessionManager` — these were being called by `agent.py` but were not defined, causing silent metric tracking failures.

#### Files Modified

| File | Change |
|------|--------|
| `agent/core/agent.py` | Idempotent teardown, AgentSession.shutdown(), LiveKit SDK event logging, usage snapshot |
| `agent/core/session.py` | Added missing metrics accumulation methods |
| `ARCHITECTURE.md` | Added Call Teardown & Resource Cleanup documentation |
| `SYSTEM_DESIGN.md` | Added Call Teardown & Billing Safety section |
| `CHANGELOG.md` | This entry |

---

### 16 July 2026 — API Integration & Database Hotfixes

#### What Changed

1. **API Integration Finalized (`POST /api/calls`)**
   - Designated as the primary external entrypoint for n8n/Make.com integrations.
   - Updated the initial HTTP response to immediately return full initialization data (`call_id`, `session_id`, `phone_number`, `agent_id`, `system_prompt`).
2. **Database Insert Hotfix**
   - Fixed a `calls_status_check` Postgres constraint error where `status="active"` was erroneously used instead of `status="in_progress"`.
   - This single constraint violation was quietly causing a cascading failure that prevented `call_transcripts` and `call_cost_breakdown` rows from saving. All DB tables now successfully populate.
3. **Webhook Payload Improvements**
   - **Removed** `call_started` webhook delivery to reduce unnecessary chatter for integrations.
   - **Added** `concise_transcript` (formatted text array) to the `call_ended` webhook payload for easy readability by LLMs and human reviewers.
   - Cost tracking (tokens and pricing) is now accurately generated for Exotel calls because the database constraints have been resolved.

### 15 July 2026 — VoiceAI Productization (Database, Transcripts, Webhooks)

#### What Changed

1. **Database Integration (`db/` package)**
   - Installed `asyncpg` for high-performance PostgreSQL access.
   - Connected to OVH Cloud PostgreSQL (`realestatemedium2402test`).
   - Created `CallRepository` with safe parameterized queries for all DB operations.
   - Added DB connection pool initialization to FastAPI lifecycle (`api/main.py`).

2. **Live Transcript Capture (Part A)**
   - Modified `agent/core/session.py` and `agent/core/agent.py` to flush each conversation turn to the `call_transcripts` table in real-time.
   - Inserted the initial call record with `status="dialing"` or `status="active"` upon call connection.
   - Updated final call metadata (status, duration, summary, sentiment) into the `calls` table upon session end.

3. **Call Trigger API (Part C)**
   - Created simplified `POST /api/calls` endpoint for generic integration.
   - Added `CallTriggerRequest` and `CallTriggerResponse` models.
   - Updated `OutboundDialer` to accept predefined `session_id_override` linking the API trigger to the LiveKit agent session.

4. **Post-Call Webhook Pipeline (Part B)**
   - Restructured webhook payload in `webhook.py` to match Retell-style: `{"event": "call_ended", "call": {...}}`.
   - Added `call_started` event webhook delivery immediately after LiveKit room connection.
   - Implemented webhook failure logging to `webhook_delivery_failures` table for debugging.
   - Updated retry backoff intervals to immediate, 30s, and 5 minutes.

5. **Demo Page & Dashboard Security (Part D)**
   - Created `tools/generate_demo_link.py` CLI script to generate signed, one-time JWT demo tokens.
   - Added `api/services/demo_token_store.py` to enforce single-use links via a persistent file (`data/used_demo_tokens.txt`).
   - Closed the main root route `/` (disabled and returns a `404 Not Found` response) to protect the admin dashboard from public access.
   - Mounted `/demo.html` in FastAPI to serve the original WebRTC browser calling dashboard (`index.html`) if a valid, unused JWT token is present in the URL parameter `t`.
   - Enabled automatic single-use consumption: once the demo dashboard is loaded via `/demo.html`, the token is immediately marked as used, preventing link sharing or reuse.

---

### 25 June 2026 — SIP Outbound Calling Integration

#### What Changed

1. **Configured LiveKit SIP Outbound Trunk**
   - Registered trunk `ST_hNPCSq2vHujw` with Exotel via the LiveKit API (`setup_trunk.py`).
   - Fixed environment variable loading for nested Pydantic configs in `config/settings.py`.
   - Exotel password field is left empty due to Exotel using IP Authentication (since the server IP is whitelisted).

2. **Added Outbound Call Backend**
   - Implemented `sip/outbound.py` using `LiveKitAPI.sip.create_sip_participant`.
   - Dispatches the AI agent via `RoomAgentDispatch` upon room creation to ensure zero delay when answering.
   - Added new API endpoint `POST /api/call/outbound` in `api/routes/call.py`.

3. **Dashboard Phone Dialer**
   - Added a new UI panel to `frontend/index.html` allowing direct outbound calls from the dashboard.
   - Connects seamlessly with existing system prompts and LLM provider selections.

---

### 23 June 2026 — Self-Hosted LiveKit + SIP Stack

#### What Changed

1. **Installed LiveKit Media Server (v1.13.1)**
   - Binary: `/usr/local/bin/livekit-server`
   - Config: `/root/livekit/config.yaml`
   - Service: `livekit-server.service`
   - Ports: 7880 (WebSocket), 7881 (WebRTC TCP), 5349 (TURN TLS), 50000-60000 (WebRTC UDP)

2. **Built & Installed LiveKit SIP Daemon (from source)**
   - Binary: `/usr/local/bin/livekit-sip` (built with Go 1.23.5)
   - Config: `/root/livekit/sip-config.yaml`
   - Service: `livekit-sip.service`
   - Ports: 5060 (SIP TCP+UDP), 10000-20000 (RTP UDP)

3. **Installed Redis**
   - Required by LiveKit Server and SIP daemon for inter-service communication
   - Binds to `127.0.0.1:6379` (internal only)
   - Service: `redis-server.service`

4. **Generated New LiveKit API Keys**
   - Stored in: `/root/livekit/.api_key` and `/root/livekit/.api_secret` (chmod 600)
   - Used in: `config.yaml`, `sip-config.yaml`, and VoiceAI `.env`

5. **Switched from LiveKit Cloud to Self-Hosted**
   - Old: `LIVEKIT_URL=wss://ai-call-agent-m74ltwf8.livekit.cloud` (commented out as backup)
   - New: `LIVEKIT_URL=ws://localhost:7880` (internal, for Python agent)
   - New: `LIVEKIT_PUBLIC_URL=wss://ai1.strategicerpcloud.com/livekit-ws/` (for browser clients)

6. **Added Nginx LiveKit WebSocket Proxy**
   - Route: `/livekit-ws/` → `127.0.0.1:7880`
   - Purpose: Browser clients connect to LiveKit via `wss://` through nginx (SSL termination)
   - Timeout: 24 hours (long-lived WebSocket for voice sessions)

7. **Updated VoiceAI Code**
   - `config/settings.py` — Added `LIVEKIT_PUBLIC_URL` field to `LiveKitConfig`
   - `api/routes/session.py` — Returns `public_url` to browser clients instead of internal `localhost` URL
   - `frontend/index.html` — Removed hardcoded LiveKit Cloud WebSocket URL, now uses API response dynamically

8. **Fixed Frontend API Base Path**
   - `apiBase` now auto-detects the path prefix (e.g., `/voiceai/`) using `window.location.pathname`
   - Fixed: API calls were going to root `/api/session/start` instead of `/voiceai/api/session/start`

#### Files Modified

| File | Change |
|------|--------|
| `/root/Chanakya/Vivek/voiceAi/.env` | Switched to self-hosted LiveKit, added `LIVEKIT_PUBLIC_URL` |
| `/root/Chanakya/Vivek/voiceAi/config/settings.py` | Added `public_url` field to `LiveKitConfig` |
| `/root/Chanakya/Vivek/voiceAi/api/routes/session.py` | Returns `public_url` for browser clients |
| `/root/Chanakya/Vivek/voiceAi/frontend/index.html` | Fixed apiBase path, removed hardcoded LiveKit URL |
| `/root/nginx/sites-available/ai1.strategicerpcloud.com` | Added `/livekit-ws/` proxy block |

#### Files Created

| File | Purpose |
|------|---------|
| `/root/livekit/config.yaml` | LiveKit Server configuration |
| `/root/livekit/sip-config.yaml` | LiveKit SIP daemon configuration |
| `/root/livekit/logs/server.log` | LiveKit Server log |
| `/root/livekit/logs/sip.log` | LiveKit SIP log |
| `/root/livekit/.api_key` | Generated API key (chmod 600) |
| `/root/livekit/.api_secret` | Generated API secret (chmod 600) |
| `/etc/systemd/system/livekit-server.service` | LiveKit Server systemd unit |
| `/etc/systemd/system/livekit-sip.service` | LiveKit SIP systemd unit |

---

### 22–23 June 2026 — VoiceAI Initial Deployment

1. Created systemd service `chanakya-voiceai.service`
2. Added to `chanakya.target` group
3. Bound API to `127.0.0.1:7218` (internal only)
4. Added nginx reverse proxy at `/voiceai/` with WebSocket support
5. Rebuilt Python venv (original was macOS-based, incompatible with Linux)
6. Added structured file-based logging (DEBUG level) to `agent/utils/logger.py`
7. Integrated into `health_check.sh` monitoring script
8. Fixed SSH `authorized_keys` formatting

---

## 📖 Common Operations

### Restart the Full VoiceAI + LiveKit Stack

```bash
# Restart in dependency order
systemctl restart redis-server
systemctl restart livekit-server
systemctl restart livekit-sip
systemctl restart chanakya-voiceai
```

### Check Everything is Running

```bash
systemctl is-active redis-server livekit-server livekit-sip chanakya-voiceai
ss -tulnp | grep -E '5060|6379|7218|7880|7881|5349'
curl -s http://127.0.0.1:7218/api/health | python3 -m json.tool
```

### View Logs

```bash
# VoiceAI agent logs
tail -f /root/Chanakya/Vivek/voiceAi/logs/voiceai.log

# LiveKit Server logs
tail -f /root/livekit/logs/server.log

# LiveKit SIP logs
tail -f /root/livekit/logs/sip.log

# All errors across VoiceAI
tail -f /root/Chanakya/Vivek/voiceAi/logs/error.log
```

### Switch Back to LiveKit Cloud (if needed)

Edit `/root/Chanakya/Vivek/voiceAi/.env`:
```bash
# Uncomment cloud lines:
LIVEKIT_URL=wss://ai-call-agent-m74ltwf8.livekit.cloud
LIVEKIT_API_KEY=APIXZYV9giUbXX9
LIVEKIT_API_SECRET=UQUaKHWekgVjqnf3PFCEnupmXAHBHUx4wOPZB19tYtQ

# Comment out or remove:
# LIVEKIT_PUBLIC_URL=wss://ai1.strategicerpcloud.com/livekit-ws/

# Then restart:
systemctl restart chanakya-voiceai
```

### After Receiving Exotel SIP Trunk Credentials

1. Add credentials to `.env`:
   ```
   SIP_ENABLED=true
   EXOTEL_SIP_HOST=<host-from-exotel>
   EXOTEL_SIP_USERNAME=<username>
   EXOTEL_SIP_PASSWORD=<password>
   EXOTEL_DID_NUMBER=<did-number>
   ```

2. Create outbound SIP trunk via LiveKit CLI or Python SDK

3. Restart: `systemctl restart chanakya-voiceai livekit-sip`

4. Test outbound call via the `CreateSIPParticipant` API

---

## 🏗️ Architecture Overview

```
Browser (user's laptop)
    │
    ▼ HTTPS (port 443)
┌────────────────────────────────────┐
│ Nginx (ai1.strategicerpcloud.com)  │
│                                    │
│ /voiceai/    → 127.0.0.1:7218     │  VoiceAI REST API + Frontend
│ /livekit-ws/ → 127.0.0.1:7880     │  LiveKit WebSocket (for browser)
└────────────────────────────────────┘

Internal (same server):
  VoiceAI Agent (127.0.0.1:7218)
      ↕ ws://localhost:7880
  LiveKit Server (*:7880, *:7881, *:5349)
      ↕ Redis (127.0.0.1:6379)
  LiveKit SIP (*:5060)

Phone Calls (Exotel):
  Exotel → SIP INVITE → :5060 → LiveKit SIP → LiveKit Server → VoiceAI Agent
  VoiceAI Agent → CreateSIPParticipant → LiveKit SIP → Exotel → Phone (outbound)
```
