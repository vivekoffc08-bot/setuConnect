# VoiceAI Monitoring & Diagnostics Guide

This document contains useful terminal commands to monitor system resource usage (RAM/CPU) and check application logs.

## 1. System Resource Monitoring

### Live Resource Usage (htop)
The best way to see real-time CPU, Memory, and Process usage.
```bash
htop
```
*(Press `q` to exit)*

### Simple Memory Snapshot
To see total, used, and free RAM in human-readable format (MB/GB):
```bash
free -h
```
**Example output:**
```
               total        used        free      shared  buff/cache   available
Mem:           15Gi       4.2Gi       8.1Gi       120Mi       3.0Gi        11Gi
Swap:          2.0Gi          0B       2.0Gi
```
*(You want to ensure "available" memory doesn't drop to 0).*

### Disk Space Snapshot
To check how much storage space is left on your server:
```bash
df -h /
```

## 2. Process-Specific Monitoring (VoiceAI)

To see exactly how much RAM and CPU the VoiceAI Python processes are using compared to everything else:
```bash
ps aux --sort=-%mem | awk 'NR<=10 {print $0}'
```
*(This shows the top 10 processes consuming the most RAM).*

## 3. Application Logs

### Main Application Log
To watch the live application log (FastAPI, routing, general errors):
```bash
tail -f /root/Chanakya/Vivek/voiceAi/logs/voiceai.log
```
*(Press `Ctrl+C` to stop watching)*

### Session Logs
To watch detailed logs of active agent calls (LiveKit events, transcriptions, LLM metrics):
```bash
tail -f /root/Chanakya/Vivek/voiceAi/logs/voiceai_sessions.log
```

### Error Logs
To check specifically for crashes or exceptions:
```bash
tail -f /root/Chanakya/Vivek/voiceAi/logs/voiceai_error.log
```

## 4. Call Teardown & Billing Verification

To verify that Exotel charges have stopped and that all AI pipelines (STT/TTS/LLM) have properly shut down, you can check the following logs:

### Verify Exotel SIP BYE Signal (SIP Level)
If you enabled SIP debug logging in LiveKit (`/root/livekit/sip-config.yaml` with `level: debug`), you can watch the raw SIP packets to confirm the BYE signal was sent to Exotel:
```bash
tail -f /root/livekit/logs/sip.log | grep -E "BYE|200 OK|INVITE"
```
*Alternatively, capture packets using `tcpdump -i any -s 0 port 5060`.*

### Verify Official LiveKit Disconnect Events
To see proof that the LiveKit room and participant disconnected properly (which triggers the SIP BYE):
```bash
tail -f /root/Chanakya/Vivek/voiceAi/logs/voiceai.log | grep "LIVEKIT EVENT"
```
You should see:
- `[LIVEKIT EVENT: participant_disconnected]` showing `participant.kind` (e.g., SIP) and `sip.callStatus`.
- `[LIVEKIT EVENT: room.disconnected]` showing the `DisconnectReason` (e.g., `ROOM_DELETED` or `CLIENT_INITIATED`).

### Verify AI Pipeline Shutdown & Usage Snapshot
To see proof that Sarvam STT/TTS and OpenAI LLM actually stopped and to see the exact tokens/seconds billed:
```bash
tail -f /root/Chanakya/Vivek/voiceAi/logs/voiceai.log | grep "TEARDOWN"
```
You should see:
- `[TEARDOWN] Step 3 — Shutting down AgentSession (STT + TTS + LLM)`
- `[TEARDOWN]   AgentSession.shutdown() OK`
- `[TEARDOWN] Step 4 — Usage snapshot` (shows exact tokens, seconds, characters).

*Note: The actual code that STARTS the polling/listening to Sarvam and OpenAI is located in `agent/core/agent.py` (`await self._agent_session.start()`). The code that STOPS it is in the `_end_call()` method of the same file (`await self._agent_session.shutdown()`).*

## 5. Useful Operations

### Generate a Demo Link
To quickly generate a new browser testing link without using the UI:
```bash
python3 tools/generate_demo_link.py \
  --prompt "You are Eva, a helpful customer support agent for Strategic ERP." \
  --agent-id "demo-agent-9" \
  --webhook "https://strategicerp.centiloquy.com/runtime/webhook/a8ac0926-da99-4d04-b38a-4e29f1d443ad/webhookTrigger/807a8bfa-deaa-46fc-a5e4-e16d61697d07"
```
*(This generates a JWT token valid for 30 minutes. You must run this from `/root/Chanakya/Vivek/voiceAi` with `venv` activated or using `PYTHONPATH`).*

### Check Active Rooms & Participants
To quickly check if there are any lingering calls, rooms, or active participants (AI or Human) on the LiveKit server, run:
```bash
python3 tools/list_active_rooms.py
```
*(This script will query the LiveKit server using your environment variables and list all active rooms and their participants in a readable format).*
