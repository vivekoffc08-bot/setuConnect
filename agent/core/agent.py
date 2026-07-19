"""
VoiceAgent — the main agent orchestrator.

This is the central class that ties everything together:
- Loads settings and prompts
- Creates the pipeline (STT → LLM → TTS)
- Manages session lifecycle
- Handles events (user speech, agent response, errors)
- Provides the entrypoint function for LiveKit workers

The same VoiceAgent is used in Phase 1 (local playground)
and Phase 2 (SIP outbound calls). Only the trigger changes.

CRITICAL: The system prompt is passed through EXACTLY as provided.
No modification. No appending. No prepending. Ever.
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from typing import Optional

from loguru import logger
from livekit import rtc
from livekit.agents import Agent, AgentSession, JobContext
from livekit import api
from livekit.protocol.room import DeleteRoomRequest

from agent.core.pipeline import PipelineBuilder
from agent.core.session import SessionManager
from agent.prompts.loader import load_prompt
from agent.services.summary import SummaryService
from agent.services.webhook import WebhookService
from agent.services.cost import calculate_call_cost
from config.settings import Settings, get_settings
from db.repository import CallRepository


# Global session store — maps session_id to SessionManager
# Used by the FastAPI layer to query session state
SESSION_STORE: dict[str, SessionManager] = {}


class VoiceAgent:
    """
    Production-ready voice AI agent.

    Orchestrates the full lifecycle: connection → greeting → conversation → shutdown.
    """

    def __init__(self, settings: Optional[Settings] = None) -> None:
        """
        Initialize the VoiceAgent.

        Args:
            settings: Application settings. Uses cached singleton if not provided.
        """
        self._settings = settings or get_settings()
        self._pipeline_builder = PipelineBuilder(self._settings)
        self._session_manager: Optional[SessionManager] = None
        self._agent_session: Optional[AgentSession] = None
        self._silence_task: Optional[asyncio.Task] = None
        self._silence_disconnect_task: Optional[asyncio.Task] = None
        self._goodbye_task: Optional[asyncio.Task] = None
        self._goodbye_detected: bool = False
        self._is_shutting_down: bool = False
        self._post_session_done: bool = False
        self._room: Optional[rtc.Room] = None
        self._api: Optional[api.LiveKitAPI] = None

    @property
    def session_manager(self) -> Optional[SessionManager]:
        """Return the current session manager."""
        return self._session_manager

    async def entrypoint(self, ctx: JobContext) -> None:
        """
        LiveKit agent entrypoint — called for each new job/room.

        This is the function passed to WorkerOptions.entrypoint_fnc.
        It connects to the room, builds the pipeline, starts the session,
        and manages the conversation lifecycle.

        The system prompt and provider config are read from job metadata
        (set by the FastAPI session/start endpoint).

        Args:
            ctx: LiveKit JobContext with room and connection info.
        """
        logger.info("="*60)
        logger.info("[AGENT ENTRYPOINT] Job received! Agent dispatched to room.")
        logger.info("[AGENT ENTRYPOINT] Job ID: {}", ctx.job.id if ctx.job else "N/A")
        logger.info("[AGENT ENTRYPOINT] Job metadata: {}", ctx.job.metadata if ctx.job else "N/A")
        logger.info("="*60)

        # 1. Connect to the LiveKit room
        await ctx.connect()
        self._room = ctx.room
        self._api = ctx.api
        logger.info("[AGENT ENTRYPOINT] Connected to room: {}", ctx.room.name)

        # 2. Parse runtime configuration from job metadata
        config = self._parse_metadata(ctx.job.metadata if ctx.job else None)

        # 3. Determine system prompt
        system_prompt = config.get("system_prompt", "")
        if not system_prompt or not system_prompt.strip():
            system_prompt = load_prompt(self._settings)
            logger.info("Using default system prompt from file")
        else:
            logger.info("Using system prompt from session metadata ({} chars)", len(system_prompt))

        # 4. Extract config from frontend (ignoring provider overrides to enforce backend defaults)
        webhook_url = config.get("webhook_url")
        session_id = config.get("session_id")
        
        # Enforce backend defaults strictly
        llm_provider = self._settings.llm.provider
        llm_model = self._settings.llm.model
        stt_provider = self._settings.stt.provider
        tts_provider = self._settings.tts.provider
        tts_voice = self._settings.tts.voice
        language = self._settings.stt.language

        # 5. Create session manager for tracking
        self._session_manager = SessionManager(
            session_id=session_id,
            llm_provider=llm_provider,
            llm_model=llm_model,
            stt_provider=stt_provider,
            tts_provider=tts_provider,
            tts_voice=tts_voice,
            language=language,
            system_prompt=system_prompt,
            webhook_url=webhook_url,
            metadata={"room_name": ctx.room.name},
        )

        # Register in global store so FastAPI can access it
        SESSION_STORE[self._session_manager.session_id] = self._session_manager

        # 6. Build the pipeline with provider overrides
        self._agent_session = self._pipeline_builder.build(
            llm_provider=llm_provider,
            llm_model=llm_model,
            stt_provider=stt_provider,
            tts_provider=tts_provider,
            tts_voice=tts_voice,
            language=language,
        )

        # 7. Create the Agent with instructions
        # CRITICAL: system_prompt is passed EXACTLY as provided. Nothing added.
        agent = Agent(instructions=system_prompt)

        # 8. Wire up event handlers
        self._setup_event_handlers(self._agent_session)

        # 9. Start the session
        await self._agent_session.start(
            room=ctx.room,
            agent=agent,
        )
        logger.info(
            "Agent session started — session_id: {}",
            self._session_manager.session_id,
        )

        # 9.5 Ensure call record and voiceagent exist in DB
        # If created via API it might exist, otherwise create it (inbound)
        phone_number = config.get("phone_number", "unknown")
        
        # Upsert agent configuration
        await CallRepository.upsert_voiceagent(
            agent_id=config.get("agent_id", "default"),
            system_prompt=system_prompt,
            webhook_url=webhook_url,
            llm_provider=llm_provider,
            llm_model=llm_model,
            stt_provider=stt_provider,
            tts_provider=tts_provider,
            tts_voice=tts_voice,
            language=language,
        )
        
        await CallRepository.insert_call(
            call_id=self._session_manager.session_id,
            agent_id=config.get("agent_id", "default"),
            status="in_progress",
            phone_number=phone_number,
            system_prompt=system_prompt,
            room_name=ctx.room.name,
            session_id=self._session_manager.session_id,
            webhook_url=webhook_url,
            dynamic_variables=config.get("dynamic_variables", {}),
        )
        # Update status to in_progress in case it was 'dialing'
        await CallRepository.update_call(
            self._session_manager.session_id,
            status="in_progress",
        )
        
        # (call_started webhook has been removed per user request)

        # 10. Wait for user to join
        call_type = config.get("call_type", "inbound")
        
        # We must wait for the user participant to be connected
        participant = await ctx.wait_for_participant()
        logger.info("User participant connected: {}", participant.identity)
        
        if call_type == "outbound":
            await self._wait_for_outbound_answer(ctx.room)

        # 11. Generate initial greeting if prompt instructs to speak first
        prompt_lower = system_prompt.lower()
        speak_first = "when the call starts, say:" in prompt_lower or "opening script" in prompt_lower or "greet the user" in prompt_lower
        
        if speak_first:
            if call_type == "outbound":
                # Add stabilization delay to prevent the first word from being clipped
                await asyncio.sleep(0.3)
            else:
                # Add stabilization for browser calls to ensure audio is flowing
                await asyncio.sleep(0.5)
            await self._agent_session.generate_reply()

        # 12. Start silence monitoring
        self._start_silence_monitor()

        # 12. Wait for disconnect — instrumented with official LiveKit SDK events
        @ctx.room.on("participant_disconnected")
        def on_participant_disconnected(participant) -> None:
            """Handle remote participant disconnect — log official LiveKit SDK data and trigger cleanup."""
            # ── Official LiveKit SDK Event: participant_disconnected ──
            p_kind = getattr(participant, 'kind', 'UNKNOWN')
            p_sid = getattr(participant, 'sid', 'N/A')
            p_identity = getattr(participant, 'identity', 'N/A')
            p_name = getattr(participant, 'name', 'N/A')
            p_attrs = dict(getattr(participant, 'attributes', {}))
            p_disconnect_reason = getattr(participant, 'disconnect_reason', 'NOT_EXPOSED_BY_SDK')

            logger.info("=" * 60)
            logger.info("[LIVEKIT EVENT: participant_disconnected]")
            logger.info("  participant.identity = {}", p_identity)
            logger.info("  participant.sid      = {}", p_sid)
            logger.info("  participant.name     = {}", p_name)
            logger.info("  participant.kind     = {} (SIP=phone, STANDARD=browser)", p_kind)
            logger.info("  participant.attributes = {}", p_attrs)
            logger.info("  participant.disconnect_reason = {}", p_disconnect_reason)
            if 'sip.callStatus' in p_attrs:
                logger.info("  sip.callStatus = {} (source: LiveKit SIP SDK)", p_attrs['sip.callStatus'])
            logger.info("=" * 60)

            if not str(p_identity).startswith("agent-"):
                # Determine hangup source from official SDK data
                initiator = "USER_HANGUP"
                kind_str = str(p_kind).upper()
                if 'SIP' in kind_str or kind_str == '3':
                    initiator = "SIP_USER_HANGUP (Exotel)"
                logger.info("[TEARDOWN] Initiating call teardown — source: {}, participant: {}",
                           initiator, p_identity)
                asyncio.create_task(self._end_call(reason=initiator))

        @ctx.room.on("disconnected")
        def on_disconnected(*args, **kwargs) -> None:
            """Handle room disconnect — log official LiveKit SDK disconnect reason."""
            # ── Official LiveKit SDK Event: room.disconnected ──
            # First positional arg is DisconnectReason (livekit.rtc.DisconnectReason)
            disconnect_reason = args[0] if args else "NOT_PROVIDED_BY_SDK_VERSION"
            logger.info("=" * 60)
            logger.info("[LIVEKIT EVENT: room.disconnected]")
            logger.info("  DisconnectReason = {} (source: livekit.rtc.DisconnectReason)", disconnect_reason)
            logger.info("  Possible values: CLIENT_INITIATED | ROOM_DELETED | SERVER_SHUTDOWN |")
            logger.info("    PARTICIPANT_REMOVED | DUPLICATE_IDENTITY | SIP_TRUNK_FAILURE")
            logger.info("=" * 60)
            asyncio.create_task(self._post_session_pipeline())

    async def _wait_for_outbound_answer(self, room: rtc.Room) -> None:
        """Wait until the SIP participant answers the call."""
        for p in room.remote_participants.values():
            if p.attributes.get("sip.callStatus") == "active":
                return
            
        future = asyncio.get_event_loop().create_future()
        
        def on_attributes_changed(changed_attributes: dict, participant: rtc.Participant):
            if participant.attributes.get("sip.callStatus") == "active":
                if not future.done():
                    future.set_result(True)

        room.on("participant_attributes_changed", on_attributes_changed)
        
        # Check again in case it changed while registering
        for p in room.remote_participants.values():
            if p.attributes.get("sip.callStatus") == "active":
                if not future.done():
                    future.set_result(True)
                break

        try:
            logger.info("Waiting for SIP participant to answer (sip.callStatus=active)...")
            await asyncio.wait_for(future, timeout=60.0)
            logger.info("SIP participant answered!")
        except asyncio.TimeoutError:
            logger.warning("Timeout waiting for SIP participant to answer")
        finally:
            room.off("participant_attributes_changed", on_attributes_changed)

    def _parse_metadata(self, metadata: Optional[str]) -> dict:
        """
        Parse job metadata JSON string into a config dict.

        Args:
            metadata: JSON string from job metadata, or None.

        Returns:
            Parsed config dict, empty dict if parsing fails.
        """
        if not metadata:
            return {}
        try:
            return json.loads(metadata)
        except (json.JSONDecodeError, TypeError) as exc:
            logger.warning("Failed to parse job metadata: {}", exc)
            return {}

    def _setup_event_handlers(self, session: AgentSession) -> None:
        """
        Register event handlers for session lifecycle events.

        Uses livekit-agents 1.3.x event names:
        - user_input_transcribed: fired when STT produces a transcript
        - conversation_item_added: fired when a ChatMessage (user or agent) is committed

        Args:
            session: The AgentSession to attach handlers to.
        """

        @session.on("user_input_transcribed")
        def on_user_transcribed(ev) -> None:
            """Handle real-time user speech transcription."""
            # ev is UserInputTranscribedEvent with .transcript and .is_final
            transcript = getattr(ev, "transcript", "")
            is_final = getattr(ev, "is_final", False)
            if is_final and self._session_manager and isinstance(transcript, str) and transcript.strip():
                self._session_manager.add_user_speech(transcript)
                
                # Cancel the hard silence disconnect since user spoke
                if self._silence_disconnect_task and not self._silence_disconnect_task.done():
                    self._silence_disconnect_task.cancel()
                    
                # If we're waiting to hang up after goodbye, cancel it (user has more to say)
                if self._goodbye_task and not self._goodbye_task.done():
                    logger.info("User spoke after goodbye. Cancelling auto-hangup.")
                    self._goodbye_task.cancel()
                    self._goodbye_detected = False
                    
                # Only reset prompt timer if we haven't said goodbye
                if not self._goodbye_detected:
                    self._reset_silence_timer()

        @session.on("conversation_item_added")
        def on_conversation_item(ev) -> None:
            """Handle committed conversation items (user and agent messages)."""
            # ev is ConversationItemAddedEvent with .item (ChatMessage)
            item = getattr(ev, "item", None)
            if item is None:
                return
            role = getattr(item, "role", None)
            text = getattr(item, "text_content", None)
            if callable(text):
                text = text()
            if not text or not isinstance(text, str) or not text.strip():
                return
            
            if role == "assistant" and self._session_manager:
                self._session_manager.add_agent_speech(text)
                self._check_for_goodbye(text)
            elif role == "user" and self._session_manager:
                # Fallback check for user goodbye
                self._check_for_goodbye(text)

        @session.on("metrics_collected")
        def on_metrics_collected(metrics) -> None:
            """Accumulate service usage metrics."""
            if not self._session_manager:
                return
            metrics_type = getattr(metrics, "type", None)
            if metrics_type == "llm_metrics":
                self._session_manager.add_llm_metrics(
                    input_tokens=getattr(metrics, "prompt_tokens", 0),
                    cached_tokens=getattr(metrics, "prompt_cached_tokens", 0),
                    output_tokens=getattr(metrics, "completion_tokens", 0),
                )
            elif metrics_type == "stt_metrics":
                self._session_manager.add_stt_metrics(
                    duration=getattr(metrics, "audio_duration", 0.0),
                )
            elif metrics_type == "tts_metrics":
                self._session_manager.add_tts_metrics(
                    characters=getattr(metrics, "characters_count", 0),
                )

    def _check_for_goodbye(self, text: str) -> None:
        """Check if the text contains a goodbye phrase and start grace timer."""
        if self._goodbye_detected:
            return
            
        text_lower = text.lower()
        phrases = [p.strip() for p in self._settings.agent.goodbye_phrases.split(",") if p.strip()]
        
        for phrase in phrases:
            # Simple substring check
            if phrase in text_lower:
                logger.info("Goodbye phrase '{}' detected. Starting auto-hangup timer.", phrase)
                self._goodbye_detected = True
                
                # Stop the normal silence prompt monitor
                if self._silence_task and not self._silence_task.done():
                    self._silence_task.cancel()
                    
                # Start grace timer
                if self._settings.agent.goodbye_grace_seconds > 0:
                    self._goodbye_task = asyncio.create_task(self._goodbye_grace_loop())
                else:
                    asyncio.create_task(self._end_call(reason="GOODBYE_IMMEDIATE"))
                break

    def _start_silence_monitor(self) -> None:
        """Start the silence timeout monitor."""
        if self._settings.agent.silence_timeout > 0:
            self._silence_task = asyncio.create_task(
                self._silence_monitor_loop()
            )
        if self._settings.agent.silence_disconnect_timeout > 0:
            self._silence_disconnect_task = asyncio.create_task(
                self._silence_disconnect_loop()
            )

    def _reset_silence_timer(self) -> None:
        """Reset the silence timer and the disconnect timer when user speaks."""
        if self._silence_task and not self._silence_task.done():
            self._silence_task.cancel()
        if self._settings.agent.silence_timeout > 0:
            self._silence_task = asyncio.create_task(
                self._silence_monitor_loop()
            )
            
        if self._silence_disconnect_task and not self._silence_disconnect_task.done():
            self._silence_disconnect_task.cancel()
        if self._settings.agent.silence_disconnect_timeout > 0:
            self._silence_disconnect_task = asyncio.create_task(
                self._silence_disconnect_loop()
            )

    async def _silence_monitor_loop(self) -> None:
        """
        Monitor for user silence and prompt if timeout is reached.

        If the user is silent for longer than the configured timeout,
        the agent will gently prompt them.
        """
        try:
            await asyncio.sleep(self._settings.agent.silence_timeout)
            
            if self._goodbye_detected:
                return
                
            if self._agent_session:
                # Avoid interrupting if the agent is actively thinking or speaking
                state = getattr(self._agent_session, "agent_state", None)
                state_str = str(state).lower() if state else ""
                
                if "speaking" in state_str or "thinking" in state_str or "generating" in state_str:
                    logger.debug("Silence timeout reached but agent is {}, restarting timer.", state_str)
                    self._reset_silence_timer()
                    return

                logger.info("Silence timeout reached — prompting user")
                await self._agent_session.generate_reply(
                    instructions=self._settings.agent.silence_prompt_message
                )
        except asyncio.CancelledError:
            pass  # Timer was reset — this is normal

    async def _goodbye_grace_loop(self) -> None:
        """Wait for grace period after goodbye, then disconnect."""
        try:
            await asyncio.sleep(self._settings.agent.goodbye_grace_seconds)
            logger.info("Goodbye grace period expired. Disconnecting call.")
            await self._end_call(reason="GOODBYE_TIMEOUT")
        except asyncio.CancelledError:
            logger.info("Goodbye grace timer cancelled.")

    async def _silence_disconnect_loop(self) -> None:
        """Hard disconnect if the user is completely silent at the start of the call."""
        try:
            await asyncio.sleep(self._settings.agent.silence_disconnect_timeout)
            logger.info("Silence disconnect timeout reached ({}s). Hanging up.", self._settings.agent.silence_disconnect_timeout)
            await self._end_call(reason="SILENCE_TIMEOUT")
        except asyncio.CancelledError:
            pass

    async def _end_call(self, *, reason: str = "UNKNOWN") -> None:
        """
        End the call with full resource cleanup and usage proof logging.

        Idempotent — safe to call multiple times (only first call executes).
        Performs: cancel tasks → delete room (SIP BYE) → shutdown AgentSession → log usage.

        Args:
            reason: Why the call is ending (for logging/debugging only).
        """
        # ── Idempotency guard ──
        if self._is_shutting_down:
            logger.debug("[TEARDOWN] _end_call() skipped — already in progress (reason: {})", reason)
            return
        self._is_shutting_down = True

        teardown_ts = datetime.now(timezone.utc)
        sid = self._session_manager.session_id if self._session_manager else "N/A"
        room_name = self._room.name if self._room else "N/A"

        logger.info("=" * 70)
        logger.info("[TEARDOWN] Call teardown initiated")
        logger.info("[TEARDOWN]   Time    = {}", teardown_ts.isoformat())
        logger.info("[TEARDOWN]   Reason  = {}", reason)
        logger.info("[TEARDOWN]   Session = {}", sid)
        logger.info("[TEARDOWN]   Room    = {}", room_name)

        # ── Step 1: Cancel background tasks ──
        logger.info("[TEARDOWN] Step 1 — Cancelling background tasks")
        cancelled = 0
        for name, t in [("silence_timer", self._silence_task),
                        ("silence_disconnect", self._silence_disconnect_task),
                        ("goodbye_timer", self._goodbye_task)]:
            if t and not t.done():
                t.cancel()
                cancelled += 1
                logger.info("[TEARDOWN]   Cancelled: {}", name)
        logger.info("[TEARDOWN]   {}/3 tasks cancelled", cancelled)

        # ── Step 2: Delete LiveKit room (sends SIP BYE to Exotel) ──
        logger.info("[TEARDOWN] Step 2 — Deleting LiveKit room")
        if self._api and self._room:
            try:
                resp = await self._api.room.delete_room(
                    DeleteRoomRequest(room=self._room.name)
                )
                logger.info("[TEARDOWN]   delete_room() response = {} (source: LiveKit Room API)",
                           resp)
                logger.info("[TEARDOWN]   Completed at {}",
                           datetime.now(timezone.utc).isoformat())
            except Exception as exc:
                logger.warning("[TEARDOWN]   delete_room() error: {} (room may already be closed)",
                              exc)
        elif self._room:
            try:
                await self._room.disconnect()
                logger.info("[TEARDOWN]   room.disconnect() at {}",
                           datetime.now(timezone.utc).isoformat())
            except Exception as exc:
                logger.warning("[TEARDOWN]   room.disconnect() error: {}", exc)
        else:
            logger.warning("[TEARDOWN]   No room reference — already destroyed")

        # ── Step 3: Shutdown AgentSession (stops STT + TTS + LLM) ──
        logger.info("[TEARDOWN] Step 3 — Shutting down AgentSession (STT + TTS + LLM)")
        if self._agent_session:
            try:
                if hasattr(self._agent_session, 'shutdown'):
                    await self._agent_session.shutdown()
                    logger.info("[TEARDOWN]   AgentSession.shutdown() OK (source: LiveKit Agents SDK)")
                elif hasattr(self._agent_session, 'aclose'):
                    await self._agent_session.aclose()
                    logger.info("[TEARDOWN]   AgentSession.aclose() OK (source: LiveKit Agents SDK)")
                else:
                    logger.warning("[TEARDOWN]   No shutdown/aclose method on AgentSession")
                logger.info("[TEARDOWN]   Completed at {}",
                           datetime.now(timezone.utc).isoformat())
                if self._session_manager:
                    s = self._session_manager.state
                    logger.info("[TEARDOWN]   Stopped STT: {} (model={})",
                               s.stt_provider, self._settings.stt.model)
                    logger.info("[TEARDOWN]   Stopped TTS: {} (voice={})",
                               s.tts_provider, s.tts_voice)
                    logger.info("[TEARDOWN]   Stopped LLM: {} (model={})",
                               s.llm_provider, s.llm_model)
            except Exception as exc:
                logger.warning("[TEARDOWN]   AgentSession shutdown error: {}", exc)
        else:
            logger.warning("[TEARDOWN]   No AgentSession to shutdown")

        # ── Step 4: Usage proof snapshot (from LiveKit metrics_collected events) ──
        if self._session_manager:
            s = self._session_manager.state
            logger.info("[TEARDOWN] Step 4 — Usage snapshot (from metrics_collected events)")
            logger.info("[TEARDOWN]   LLM ({} {}): in={} cached={} out={} tokens",
                       s.llm_provider, s.llm_model,
                       s.llm_input_tokens, s.llm_cached_tokens, s.llm_output_tokens)
            logger.info("[TEARDOWN]   STT ({}): {:.2f} billed seconds",
                       s.stt_provider, s.stt_billed_seconds)
            logger.info("[TEARDOWN]   TTS ({} voice={}): {} billed chars",
                       s.tts_provider, s.tts_voice, s.tts_billed_characters)
            logger.info("[TEARDOWN]   Duration: {:.1f}s",
                       self._session_manager.duration_seconds)

        elapsed = (datetime.now(timezone.utc) - teardown_ts).total_seconds()
        logger.info("[TEARDOWN] Teardown completed in {:.3f}s", elapsed)
        logger.info("=" * 70)

    async def _post_session_pipeline(self) -> None:
        """
        Run the post-session pipeline: summary + webhook delivery + DB update.

        1. End the session
        2. Generate summary via Sarvam LLM
        3. Send webhook payload
        4. Update DB call record
        """
        if self._post_session_done:
            logger.debug("[POST-SESSION] Pipeline already completed, skipping duplicate run")
            return
        self._post_session_done = True

        if not self._session_manager:
            return

        # End the session
        state = self._session_manager.end_session("completed")

        # Generate summary
        try:
            summary_service = SummaryService(self._settings)
            summary, sentiment = await summary_service.generate_summary(
                self._session_manager.transcript
            )
            self._session_manager.set_summary(summary, sentiment)
            logger.info("Summary generated for session {}", self._session_manager.session_id)
        except Exception as exc:
            logger.error("Failed to generate summary: {}", exc)

        # Calculate exact costs
        cost_info = calculate_call_cost(self._session_manager.state)
        total_cost_inr = cost_info.get("total_cost_inr", 0.0)
        
        # Insert cost breakdown into DB
        for item in cost_info.get("breakdown", []):
            asyncio.create_task(
                CallRepository.insert_cost_breakdown(
                    call_id=self._session_manager.session_id,
                    provider=item["provider"],
                    unit_type=item["unit_type"],
                    input_quantity=item["input_quantity"],
                    output_quantity=item["output_quantity"],
                    cached_quantity=item["cached_quantity"],
                    rate_details=item["rate_details"],
                    cost_usd=item["cost_usd"],
                    cost_inr=item["cost_inr"],
                )
            )

        # Send webhook
        webhook_url = self._session_manager.state.webhook_url
        webhook_status = "none"
        if webhook_url:
            try:
                webhook_service = WebhookService(self._settings)
                payload = self._session_manager.to_dict()
                payload["duration_seconds"] = self._session_manager.duration_seconds
                payload["cost_breakdown"] = cost_info.get("breakdown", [])
                payload["total_cost_inr"] = total_cost_inr
                
                status = await webhook_service.deliver(
                    url=webhook_url,
                    event_type="call_ended",
                    payload=payload,
                    call_id=self._session_manager.session_id,
                )
                webhook_status = "success" if status == "delivered" else "failed"
                logger.info("Webhook delivery status: {}", status)
            except Exception as exc:
                webhook_status = "error"
                logger.error("Webhook delivery failed: {}", exc)
                
        # Update DB
        try:
            await CallRepository.update_call(
                self._session_manager.session_id,
                status=self._session_manager.state.status,
                ended_at=self._session_manager.state.ended_at,
                duration_seconds=self._session_manager.duration_seconds,
                summary=self._session_manager.state.summary,
                sentiment=self._session_manager.state.sentiment,
                webhook_status=webhook_status,
                total_cost_inr=total_cost_inr,
            )
            
            await CallRepository.insert_transcript_record(
                call_id=self._session_manager.session_id,
                transcript=[t.model_dump() for t in self._session_manager.transcript],
                concise_transcript=self._session_manager.state.concise_transcript,
                summary=self._session_manager.state.summary,
                sentiment=self._session_manager.state.sentiment,
            )
        except Exception as exc:
            logger.error("Failed to update call record in DB: {}", exc)

        # Clean up SESSION_STORE to prevent memory leaks
        try:
            if self._session_manager.session_id in SESSION_STORE:
                del SESSION_STORE[self._session_manager.session_id]
                logger.info("[POST-SESSION] Cleaned up SESSION_STORE for session {}",
                           self._session_manager.session_id)
        except Exception as exc:
            logger.warning("[POST-SESSION] Failed to clean SESSION_STORE: {}", exc)

    async def shutdown(self) -> Optional[dict]:
        """
        Gracefully shut down the agent and return session data.

        Delegates to _end_call() for proper resource cleanup,
        then runs the post-session pipeline if not already done.

        Returns:
            Session state dictionary if a session was active, None otherwise.
        """
        await self._end_call(reason="AGENT_SHUTDOWN")

        result = None
        if self._session_manager:
            await self._post_session_pipeline()
            result = self._session_manager.to_dict()
            logger.info(
                "Agent shutdown — session {} completed",
                self._session_manager.session_id,
            )

        return result
