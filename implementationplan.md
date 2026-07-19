# VoiceAI Platform Productization — Implementation Plan

> **Scope:** All changes are within `/root/Chanakya/Vivek/voiceAi/` only.
> **PostgreSQL:** Already running on server (v14). Schemas provided here; DB connection wiring deferred until creds are provided.
> **Principle:** Extend existing code where it already handles the concern. Create new files only for genuinely new capabilities.

---

## Current Architecture Snapshot (What Already Exists)

Before proposing changes, here's what's already built and how data flows today:

```
POST /api/call/outbound  →  OutboundDialer.dial()  →  LiveKit Room + Agent Dispatch + SIP Participant
                                                            ↓
                                                    VoiceAgent.entrypoint()
                                                            ↓
                                                    SessionManager (in-memory)
                                                      ├── add_user_speech()    ← user_input_transcribed event
                                                      └── add_agent_speech()   ← conversation_item_added event
                                                            ↓ (on room disconnect)
                                                    _post_session_pipeline()
                                                      ├── SummaryService.generate_summary()
                                                      └── WebhookService.deliver()  (HMAC-signed, 3 retries)
```

| Existing File | Already Handles | Gap |
|---|---|---|
| [api/routes/call.py](file:///root/Chanakya/Vivek/voiceAi/api/routes/call.py) | `POST /api/call/outbound` — accepts phone_number, system_prompt, provider overrides | Too many fields; needs a simpler `POST /api/calls` with just `prompt` + `number` |
| [sip/outbound.py](file:///root/Chanakya/Vivek/voiceAi/sip/outbound.py) | `OutboundDialer.dial()` — creates room, dispatches agent, dials SIP | Works as-is, no changes needed |
| [agent/core/agent.py](file:///root/Chanakya/Vivek/voiceAi/agent/core/agent.py) | Event handlers for transcription, post-session pipeline | Needs: DB flush of transcripts, `call_started` webhook, recording egress start |
| [agent/core/session.py](file:///root/Chanakya/Vivek/voiceAi/agent/core/session.py) | In-memory `SessionManager` with `TranscriptEntry` list | Needs: `turn_index` counter, DB persistence hook |
| [agent/services/webhook.py](file:///root/Chanakya/Vivek/voiceAi/agent/services/webhook.py) | HMAC-SHA256 signing, exponential backoff retry (3 attempts) | Needs: Retell-style payload format, failure logging to DB, `call_started` event |
| [agent/services/summary.py](file:///root/Chanakya/Vivek/voiceAi/agent/services/summary.py) | Sarvam LLM summary generation | Works as-is |
| [config/settings.py](file:///root/Chanakya/Vivek/voiceAi/config/settings.py) | Pydantic settings with all provider configs | Needs: `DatabaseConfig`, `DemoConfig`, `MinIOConfig` sections |
| [api/main.py](file:///root/Chanakya/Vivek/voiceAi/api/main.py) | FastAPI app with CORS, route registration | Needs: demo router registration, startup tasks for token pruning |

---

## End-to-End Data Flow (After Implementation)

```
                    ┌─────────────────────────────────┐
                    │  POST /api/calls                │  (Part C — simplified trigger)
                    │  { "prompt": "...", "number": "…" } │
                    └──────────┬──────────────────────┘
                               │
                               ▼
                    OutboundDialer.dial()  (existing, unchanged)
                               │
                    ┌──────────▼──────────────────────┐
                    │  INSERT INTO calls (status=dialing) │  (Part F — DB record created)
                    │  Fire call_started webhook       │  (Part B — optional)
                    └──────────┬──────────────────────┘
                               │
                               ▼
                    VoiceAgent.entrypoint() joins room
                    Start Room Composite Egress (audio_only)  ← Part E
                               │
              ┌────────────────┼────────────────┐
              ▼                ▼                ▼
        user speaks      agent speaks     silence/goodbye
              │                │                │
              ▼                ▼                │
        INSERT INTO call_transcripts            │   ← Part A (incremental DB flush)
        (turn-by-turn, crash-resilient)         │
              │                │                │
              └────────────────┼────────────────┘
                               │
                               ▼
                    Room disconnects → _post_session_pipeline()
                               │
                    ┌──────────▼──────────────────────┐
                    │  UPDATE calls SET status, ended_at, │
                    │    summary, duration, recording_path │  (Part F)
                    │  Fire call_ended webhook (Retell fmt) │  (Part B)
                    │  Log failures → webhook_delivery_failures │
                    └─────────────────────────────────┘
```

---

## Part A — Live Transcript Capture

### What changes, what doesn't

| File | Action | What |
|---|---|---|
| [agent/core/session.py](file:///root/Chanakya/Vivek/voiceAi/agent/core/session.py) | MODIFY | Add `turn_index` counter to `SessionManager`. Each `add_user_speech()` / `add_agent_speech()` increments it and calls the DB persistence hook. |
| `db/repository.py` | NEW | Database access layer. Contains `CallRepository` with methods: `insert_call()`, `update_call()`, `insert_transcript_turn()`, `insert_webhook_failure()`, `get_call()`, `get_transcript()`. Uses `asyncpg` for async Postgres access. Connection pool initialized once on startup. **DB connection wiring left blank until creds provided.** |
| [agent/core/agent.py](file:///root/Chanakya/Vivek/voiceAi/agent/core/agent.py) | MODIFY (minimal) | In the existing `on_user_transcribed` and `on_conversation_item` handlers, add a single line to call `db.insert_transcript_turn()` after the existing `session_manager.add_user_speech()` / `add_agent_speech()` calls. |

### Design Decision: Why direct DB writes, not a buffer

The requirement says "resilient to process crash — flush incrementally." A buffer that flushes periodically would lose data on crash. Direct `INSERT` per turn is the simplest crash-resilient approach. At the expected call volume (single-digit concurrent calls), one INSERT per ~5-10 seconds per call is negligible load on a local PostgreSQL.

> [!NOTE]
> The existing `SessionManager` in-memory transcript list is **kept as-is** — it's still used by the summary service and webhook payload assembly. The DB writes are a parallel persistence path, not a replacement.

---

## Part B — Post-Call Webhook Pipeline

### What changes, what doesn't

| File | Action | What |
|---|---|---|
| [agent/services/webhook.py](file:///root/Chanakya/Vivek/voiceAi/agent/services/webhook.py) | MODIFY | Add `deliver_call_ended()` method that assembles the Retell-style payload format. Add `deliver_call_started()` for the lightweight start event. Add `_log_delivery_failure()` that writes to `webhook_delivery_failures` table via `CallRepository`. Increase retry backoff to match spec: immediate, +30s, +5min. |
| [agent/core/agent.py](file:///root/Chanakya/Vivek/voiceAi/agent/core/agent.py) | MODIFY | In `_post_session_pipeline()`: after summary generation, call `webhook.deliver_call_ended()` with full Retell payload. In `entrypoint()`: after session start, optionally fire `deliver_call_started()`. Also `UPDATE calls` row with final status/summary/duration. |
| [agent/core/agent.py](file:///root/Chanakya/Vivek/voiceAi/agent/core/agent.py) | MODIFY | Add `disconnect_reason` tracking — capture why the call ended (user hangup, agent goodbye, silence timeout, media timeout, error). |

### Retell-style Payload Shape

```json
{
  "event": "call_ended",
  "call_id": "uuid",
  "agent_id": "default",
  "status": "completed",
  "started_at": "2026-07-15T10:00:00Z",
  "ended_at": "2026-07-15T10:05:00Z",
  "duration_seconds": 300,
  "disconnect_reason": "agent_goodbye",
  "dynamic_variables": {},
  "transcript": [
    { "role": "agent", "text": "Hello...", "timestamp": "..." },
    { "role": "user", "text": "Hi...", "timestamp": "..." }
  ],
  "summary": "The agent discussed...",
  "recording_url": null
}
```

### Idempotency

The `_post_session_pipeline()` already only runs once (triggered by the room `disconnected` event). We add a guard: check if `calls.status` is already `completed`/`failed` before running the pipeline. This prevents duplicate webhook fires if somehow triggered twice.

---

## Part C — Call-Trigger Endpoint

### What changes, what doesn't

> [!IMPORTANT]
> An outbound call endpoint **already exists** at `POST /api/call/outbound` in [api/routes/call.py](file:///root/Chanakya/Vivek/voiceAi/api/routes/call.py). It accepts `phone_number`, `system_prompt`, and optional provider overrides. The spec asks for a simpler `POST /api/calls` with just `{ "prompt", "number" }`.

**Decision:** Add `POST /api/calls` as the new canonical endpoint (simple, generic, Centiloquy-friendly). Keep `POST /api/call/outbound` as-is for backward compatibility with the existing dashboard.

| File | Action | What |
|---|---|---|
| [api/routes/call.py](file:///root/Chanakya/Vivek/voiceAi/api/routes/call.py) | MODIFY | Add `POST /api/calls` endpoint with minimal `{ "prompt": str, "number": str }` body. Internally delegates to the same `OutboundDialer.dial()`. Also creates the `calls` DB row before returning. Returns `{ "call_id": "..." }` immediately. |
| [api/models/call.py](file:///root/Chanakya/Vivek/voiceAi/api/models/call.py) | MODIFY | Add `CallTriggerRequest` and `CallTriggerResponse` models. |
| [sip/outbound.py](file:///root/Chanakya/Vivek/voiceAi/sip/outbound.py) | NO CHANGE | Works as-is. The new endpoint calls it the same way the old one does. |

### No auth on this route

Per the spec: this is server-to-server only, behind nginx (bound to `127.0.0.1:7218`). Not exposed to the internet. No API keys needed.

---

## Part D — Demo Page Auth

### What's new (all net-new files)

| File | Action | What |
|---|---|---|
| `tools/generate_demo_link.py` | NEW | CLI script (Python, not JS — matches our stack) that generates a signed JWT with `purpose: demo`, 30-min expiry. Prints the full URL. Uses `PyJWT` library. |
| `api/routes/demo.py` | NEW | Two routes: `GET /demo` (serves index.html after JWT verification), `POST /demo/trigger-call` (verifies JWT + single-use check + forwards to internal call API). |
| `api/services/demo_token_store.py` | NEW | `DemoTokenStore` class: loads `used_demo_tokens.txt` on init, provides `is_used()` / `mark_used()` with `asyncio.Lock` for atomicity, prunes expired entries on startup and hourly. |
| [api/main.py](file:///root/Chanakya/Vivek/voiceAi/api/main.py) | MODIFY | Register demo router. Start periodic pruning task on startup. |
| [config/settings.py](file:///root/Chanakya/Vivek/voiceAi/config/settings.py) | MODIFY | Add `DemoConfig` with `demo_token_secret` and `demo_base_url` fields. |
| `.env` | MODIFY | Add `DEMO_TOKEN_SECRET=<random-string>` and `DEMO_BASE_URL=https://ai1.strategicerpcloud.com/voiceai` |

### Why Python instead of JS for the CLI script

The entire codebase is Python. Using Python means no Node.js dependency. `PyJWT` is a single lightweight package. The spec's JS example was illustrative, not prescriptive.

### Token Store Design

```
used_demo_tokens.txt  (one token per line, append-only during use, rewritten on prune)
```

- On startup: read file → decode each token's `exp` → discard expired → load remainder into `set()`
- On `POST /demo/trigger-call`: acquire `asyncio.Lock` → check set → append to file → add to set → release lock → forward call
- Every 60 min: acquire lock → prune expired from set and rewrite file → release lock

> [!NOTE]
> Using a flat `.txt` file (one token per line) instead of JSON. Simpler to append atomically, no parse-entire-file-on-every-write overhead.

---

## Part E — Call Recording (MinIO + LiveKit Egress)

> [!WARNING]
> Docker is **not installed** on this server. MinIO and LiveKit Egress both need deployment. This part requires either installing Docker or running them as native binaries/systemd services. **Recommend deferring Part E to a separate task** after Parts A-D are shipped, since it has infrastructure dependencies that need separate planning.

### Proposed approach (for when we're ready)

| Component | Deployment | Config |
|---|---|---|
| **MinIO** | Native binary as systemd service (like LiveKit) OR install Docker for this | Persistent data at `/root/minio/data`, API on port 9000, console on 9001 |
| **LiveKit Egress** | Native binary as systemd service | Config at `/root/livekit/egress-config.yaml`, connects to same Redis at `localhost:6379` |
| **S3 storage config** | Egress config | `endpoint: http://localhost:9000`, bucket: `call-recordings`, scoped access key |

### Code changes (when ready)

| File | Action | What |
|---|---|---|
| [agent/core/agent.py](file:///root/Chanakya/Vivek/voiceAi/agent/core/agent.py) | MODIFY | In `entrypoint()`, after session start: call `lk.room_composite_egress.start()` with `audio_only=True` |
| `agent/services/recording.py` | NEW | `RecordingService` — starts egress via LiveKit API, polls/receives egress completion, extracts MinIO object path, updates `calls.recording_path` |
| [config/settings.py](file:///root/Chanakya/Vivek/voiceAi/config/settings.py) | MODIFY | Add `MinIOConfig` with endpoint, access_key, secret_key, bucket |

### Presigned URL generation

When a dashboard requests playback, a new endpoint `GET /api/calls/{call_id}/recording` generates a presigned URL (15-min expiry) from the stored object path using the `boto3` S3 client pointed at MinIO. **No permanent URL is ever stored.**

---

## Part F — PostgreSQL Schema

> [!IMPORTANT]
> PostgreSQL 14 is already running on the server. The schemas below are ready to run. DB connection wiring (asyncpg pool, creds in `.env`) will be done after you provide the credentials.

### Table: `calls`

```sql
CREATE TABLE calls (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id        TEXT NOT NULL DEFAULT 'default',
    status          TEXT NOT NULL DEFAULT 'dialing'
                    CHECK (status IN ('dialing', 'ringing', 'in_progress', 'completed', 'failed', 'no_answer', 'error')),
    phone_number    TEXT NOT NULL,
    system_prompt   TEXT,
    started_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    ended_at        TIMESTAMPTZ,
    duration_seconds REAL,
    disconnect_reason TEXT,
    summary         TEXT,
    sentiment       TEXT CHECK (sentiment IN ('positive', 'neutral', 'negative')),
    dynamic_variables JSONB DEFAULT '{}',
    recording_path  TEXT,                -- MinIO object key, NOT a URL
    room_name       TEXT,
    session_id      TEXT,
    webhook_url     TEXT,
    webhook_status  TEXT DEFAULT 'pending'
                    CHECK (webhook_status IN ('pending', 'delivered', 'failed', 'skipped')),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Dashboard list view: filter by agent, sort by date, filter by status
CREATE INDEX idx_calls_agent_id ON calls (agent_id);
CREATE INDEX idx_calls_started_at ON calls (started_at DESC);
CREATE INDEX idx_calls_status ON calls (status);
CREATE INDEX idx_calls_agent_started ON calls (agent_id, started_at DESC);
```

### Table: `call_transcripts`

```sql
CREATE TABLE call_transcripts (
    id          BIGSERIAL PRIMARY KEY,
    call_id     UUID NOT NULL REFERENCES calls(id) ON DELETE CASCADE,
    turn_index  INTEGER NOT NULL,
    role        TEXT NOT NULL CHECK (role IN ('user', 'agent')),
    text        TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE (call_id, turn_index)
);

-- Detail view: load transcript for a specific call, ordered
CREATE INDEX idx_transcripts_call_id ON call_transcripts (call_id, turn_index);
```

### Table: `agents` (for future use / demo page)

```sql
CREATE TABLE agents (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name            TEXT NOT NULL,
    system_prompt   TEXT,
    webhook_url     TEXT,
    webhook_secret  TEXT,               -- per-agent HMAC signing secret
    llm_provider    TEXT DEFAULT 'openai',
    llm_model       TEXT DEFAULT 'gpt-5.6-luna',
    stt_provider    TEXT DEFAULT 'sarvam',
    tts_provider    TEXT DEFAULT 'sarvam',
    tts_voice       TEXT DEFAULT 'shreya',
    language        TEXT DEFAULT 'en-IN',
    is_active       BOOLEAN DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

### Table: `webhook_delivery_failures`

```sql
CREATE TABLE webhook_delivery_failures (
    id              BIGSERIAL PRIMARY KEY,
    call_id         UUID NOT NULL REFERENCES calls(id) ON DELETE CASCADE,
    webhook_url     TEXT NOT NULL,
    event_type      TEXT NOT NULL CHECK (event_type IN ('call_started', 'call_ended')),
    payload         JSONB NOT NULL,
    error_message   TEXT,
    attempts        INTEGER NOT NULL DEFAULT 0,
    last_attempt_at TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_webhook_failures_call_id ON webhook_delivery_failures (call_id);
CREATE INDEX idx_webhook_failures_created ON webhook_delivery_failures (created_at DESC);
```

### Indexing Rationale

| Index | Query Pattern |
|---|---|
| `idx_calls_agent_started` | Dashboard: "Show me all calls for agent X, newest first" |
| `idx_calls_status` | Dashboard: "Show me all failed calls" |
| `idx_transcripts_call_id` | Detail view: "Load transcript for call X in order" |
| `idx_webhook_failures_created` | Admin: "Show recent webhook failures" |

---

## New File Structure (net-new files only)

```
voiceAi/
├── db/
│   ├── __init__.py
│   ├── repository.py          ← CallRepository (asyncpg, all DB operations)
│   ├── connection.py          ← Connection pool setup (wiring deferred)
│   └── schema.sql             ← All CREATE TABLE statements above
├── api/
│   ├── routes/
│   │   ├── demo.py            ← GET /demo, POST /demo/trigger-call
│   │   └── (call.py modified) ← POST /api/calls added
│   └── services/
│       └── demo_token_store.py ← DemoTokenStore (flat file + in-memory set)
├── tools/
│   └── generate_demo_link.py  ← CLI script for demo token generation
└── data/
    └── used_demo_tokens.txt   ← Persisted used tokens (created at runtime)
```

---

## Execution Order

| Phase | Parts | Dependencies | Estimated Effort |
|---|---|---|---|
| **Phase 1** | F (schema only) | None — just SQL files | 1 hour |
| **Phase 2** | C (POST /api/calls) | None — uses existing OutboundDialer | 2 hours |
| **Phase 3** | D (demo auth) | PyJWT dependency | 3 hours |
| **Phase 4** | A + B (transcript capture + webhooks) | Phase 1 schemas + DB creds | 4 hours |
| **Phase 5** | E (recording) | Docker/MinIO infra setup | Separate task |

> [!IMPORTANT]
> **Phases 1-3 can be implemented immediately** without DB credentials. Phase 4 needs the creds. Phase 5 needs Docker or native MinIO installation.

---

## Dependencies to Add

| Package | Purpose | Part |
|---|---|---|
| `asyncpg` | Async PostgreSQL driver | A, B, F |
| `PyJWT` | JWT sign/verify for demo tokens | D |

> [!NOTE]
> `boto3` (for MinIO presigned URLs) is deferred to Part E.

---

## Files NOT Changed

The following files are explicitly **untouched**:
- `agent/core/pipeline.py` — STT/LLM/TTS wiring, no changes
- `agent/providers/*` — all provider factories, no changes
- `agent/prompts/*` — system prompt loading, no changes
- `sip/outbound.py` — SIP dialing logic, no changes
- `sip/setup_trunk.py` — trunk setup, no changes
- `run_local.py` — entrypoint, no changes (startup tasks go in `api/main.py`)
- `frontend/index.html` — demo page UI changes are out of scope (only the serving route changes)
- `/root/livekit/config.yaml` — LiveKit server config, no changes
- `/root/livekit/sip-config.yaml` — SIP config, no changes

---

## Open Questions

1. **DB credentials:** When you're ready, provide the PostgreSQL host, port, database name, username, and password. I'll wire them into `config/settings.py` as `DATABASE_URL`.

2. **Part E timing:** Docker is not installed on this server. Should we (a) install Docker and deploy MinIO+Egress as containers, (b) install MinIO as a native binary/systemd service, or (c) defer Part E entirely until after A-D are shipped?

3. **Agent ID:** The spec references `agent_id` in payloads. Currently the system has no agent registry — there's just one agent (`voice-agent`). Should we use a hardcoded `"default"` agent_id for now and wire up the `agents` table later, or create a minimal agent CRUD alongside this work?

4. **Demo page phone number:** The `POST /demo/trigger-call` needs to know what phone number to call. Should the demo link contain the client's phone number (embedded in the JWT), or should the demo page have an input field where the client enters their number?

## Verification Plan

### Automated Tests
- `pytest tests/test_call_trigger.py` — test `POST /api/calls` returns call_id, validates input
- `pytest tests/test_demo_token_store.py` — test token storage, single-use enforcement, pruning
- `pytest tests/test_webhook_payload.py` — test Retell-style payload assembly and HMAC signing

### Manual Verification
- Trigger outbound call via `POST /api/calls` → verify call connects and DB row is created
- Verify transcript rows appear in `call_transcripts` during an active call
- Verify `call_ended` webhook fires after disconnect with correct payload
- Generate demo link → open in browser → trigger call → verify single-use enforcement
