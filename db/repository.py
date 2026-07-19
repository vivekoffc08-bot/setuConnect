"""
Call repository — all database operations for calls, transcripts, and webhook failures.

Uses asyncpg parameterized queries exclusively (no string concatenation)
to prevent SQL injection. All methods degrade gracefully if the DB pool
is not available (returns None / logs warning instead of crashing).
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from loguru import logger

from db.connection import get_pool


class CallRepository:
    """
    Data access layer for calls, call_transcripts, and webhook_delivery_failures.

    All queries use parameterized statements via asyncpg's native protocol.
    Methods return None/empty list if DB is unavailable rather than raising,
    so the agent can continue operating even without DB connectivity.
    """

    # ── calls table ──────────────────────────────────────────────

    @staticmethod
    async def insert_call(
        *,
        call_id: str,
        agent_id: str = "default",
        status: str = "dialing",
        phone_number: str,
        system_prompt: Optional[str] = None,
        room_name: Optional[str] = None,
        session_id: Optional[str] = None,
        webhook_url: Optional[str] = None,
        dynamic_variables: Optional[Dict[str, Any]] = None,
    ) -> Optional[str]:
        """
        Insert a new call record. Returns the call_id on success.
        """
        async def _do_op() -> Optional[str]:
            pool = get_pool()
            if pool is None:
                logger.warning("DB not available — skipping insert_call for {}", call_id)
                return None

            dv_json = json.dumps(dynamic_variables or {})
            try:
                await pool.execute(
                    """
                    INSERT INTO calls (
                        id, agent_id, status, phone_number, system_prompt,
                        room_name, session_id, webhook_url, dynamic_variables
                    ) VALUES ($1::uuid, $2, $3, $4, $5, $6, $7, $8, $9::jsonb)
                    ON CONFLICT (id) DO NOTHING
                    """,
                    UUID(call_id),
                    agent_id,
                    status,
                    phone_number,
                    system_prompt,
                    room_name,
                    session_id,
                    webhook_url,
                    dv_json,
                )
                logger.debug("Inserted call record: {}", call_id)
                return call_id
            except Exception as exc:
                logger.error("Failed to insert call {}: {}", call_id, exc)
                return None
                
        from db.connection import run_on_db
        return await run_on_db(_do_op())

    @staticmethod
    async def update_call(
        call_id: str,
        **fields: Any,
    ) -> bool:
        """
        Update specific fields on a call record.

        Only updates columns that are explicitly passed. Uses a safe
        allow-list of column names to prevent injection via key names.
        """
        async def _do_op() -> bool:
            pool = get_pool()
            if pool is None:
                logger.warning("DB not available — skipping update_call for {}", call_id)
                return False

            # Allow-list of updatable columns
            allowed = {
                "status", "ended_at", "duration_seconds", "disconnect_reason",
                "summary", "sentiment", "recording_path", "webhook_status",
                "webhook_url", "dynamic_variables", "updated_at", "total_cost_inr",
            }

            # Filter to allowed keys and build SET clause
            updates = {k: v for k, v in fields.items() if k in allowed}
            if not updates:
                return True  # nothing to update

            # Always update updated_at
            if "updated_at" not in updates:
                updates["updated_at"] = datetime.utcnow()

            # Build parameterized SET clause
            set_parts = []
            values = []
            for i, (col, val) in enumerate(updates.items(), start=1):
                if col == "dynamic_variables":
                    set_parts.append(f"{col} = ${i}::jsonb")
                    values.append(json.dumps(val) if isinstance(val, dict) else val)
                else:
                    set_parts.append(f"{col} = ${i}")
                    values.append(val)

            set_clause = ", ".join(set_parts)
            values.append(UUID(call_id))
            idx = len(values)

            try:
                await pool.execute(
                    f"UPDATE calls SET {set_clause} WHERE id = ${idx}::uuid",
                    *values,
                )
                logger.debug("Updated call {}: {}", call_id, list(updates.keys()))
                return True
            except Exception as exc:
                logger.error("Failed to update call {}: {}", call_id, exc)
                return False
                
        from db.connection import run_on_db
        return await run_on_db(_do_op())

    @staticmethod
    async def get_call(call_id: str) -> Optional[Dict[str, Any]]:
        """Fetch a single call record by ID."""
        async def _do_op() -> Optional[Dict[str, Any]]:
            pool = get_pool()
            if pool is None:
                return None

            try:
                row = await pool.fetchrow(
                    "SELECT * FROM calls WHERE id = $1::uuid",
                    UUID(call_id),
                )
                return dict(row) if row else None
            except Exception as exc:
                logger.error("Failed to fetch call {}: {}", call_id, exc)
                return None
                
        from db.connection import run_on_db
        return await run_on_db(_do_op())

    # ── voiceagents table ──────────────────────────────────────────

    @staticmethod
    async def upsert_voiceagent(
        *,
        agent_id: str,
        system_prompt: str,
        webhook_url: Optional[str] = None,
        llm_provider: str = "openai",
        llm_model: str = "gpt-4o",
        stt_provider: str = "deepgram",
        tts_provider: str = "sarvam",
        tts_voice: str = "shreya",
        language: str = "en-IN",
    ) -> bool:
        """
        Upsert a voice agent record.
        """
        async def _do_op() -> bool:
            pool = get_pool()
            if pool is None:
                return False

            try:
                await pool.execute(
                    """
                    INSERT INTO voiceagents (
                        id, name, system_prompt, webhook_url,
                        llm_provider, llm_model, stt_provider,
                        tts_provider, tts_voice, language,
                        is_active, created_at, updated_at
                    ) VALUES (
                        $1, $2, $3, $4,
                        $5, $6, $7,
                        $8, $9, $10,
                        true, NOW(), NOW()
                    )
                    ON CONFLICT (id) DO UPDATE SET
                        name = EXCLUDED.name,
                        system_prompt = EXCLUDED.system_prompt,
                        webhook_url = EXCLUDED.webhook_url,
                        llm_provider = EXCLUDED.llm_provider,
                        llm_model = EXCLUDED.llm_model,
                        stt_provider = EXCLUDED.stt_provider,
                        tts_provider = EXCLUDED.tts_provider,
                        tts_voice = EXCLUDED.tts_voice,
                        language = EXCLUDED.language,
                        updated_at = NOW()
                    """,
                    UUID(agent_id),
                    f"Agent {agent_id}",
                    system_prompt,
                    webhook_url,
                    llm_provider,
                    llm_model,
                    stt_provider,
                    tts_provider,
                    tts_voice,
                    language,
                )
                logger.debug("Upserted voiceagent: {}", agent_id)
                return True
            except Exception as exc:
                logger.error("Failed to upsert voiceagent {}: {}", agent_id, exc)
                return False
                
        from db.connection import run_on_db
        return await run_on_db(_do_op())

    # ── call_transcripts table ───────────────────────────────────

    @staticmethod
    async def insert_transcript_record(
        *,
        call_id: str,
        transcript: List[Dict[str, Any]],
        concise_transcript: List[str],
        summary: Optional[str] = None,
        sentiment: Optional[str] = None,
    ) -> bool:
        """
        Insert a consolidated transcript record after a call ends.
        """
        async def _do_op() -> bool:
            pool = get_pool()
            if pool is None:
                logger.debug("DB not available — skipping transcript record for call {}", call_id)
                return False

            try:
                await pool.execute(
                    """
                    INSERT INTO call_transcripts (
                        call_id, transcript, concise_transcript, summary, sentiment
                    )
                    VALUES ($1::uuid, $2::jsonb, $3, $4, $5)
                    ON CONFLICT (call_id) DO UPDATE SET
                        transcript = EXCLUDED.transcript,
                        concise_transcript = EXCLUDED.concise_transcript,
                        summary = EXCLUDED.summary,
                        sentiment = EXCLUDED.sentiment
                    """,
                    UUID(call_id),
                    json.dumps(transcript),
                    concise_transcript,
                    summary,
                    sentiment,
                )
                logger.debug("Inserted consolidated transcript record for call {}", call_id)
                return True
            except Exception as exc:
                logger.error("Failed to insert transcript record for call {}: {}", call_id, exc)
                return False
                
        from db.connection import run_on_db
        return await run_on_db(_do_op())

    @staticmethod
    async def get_transcript_record(call_id: str) -> Optional[Dict[str, Any]]:
        """Fetch the consolidated transcript record for a call."""
        async def _do_op() -> Optional[Dict[str, Any]]:
            pool = get_pool()
            if pool is None:
                return None

            try:
                row = await pool.fetchrow(
                    """
                    SELECT transcript, concise_transcript, summary, sentiment, created_at
                    FROM call_transcripts
                    WHERE call_id = $1::uuid
                    """,
                    UUID(call_id),
                )
                return dict(row) if row else None
            except Exception as exc:
                logger.error("Failed to fetch transcript record for call {}: {}", call_id, exc)
                return None
                
        from db.connection import run_on_db
        return await run_on_db(_do_op())

    # ── webhook_delivery_failures table ──────────────────────────

    @staticmethod
    async def insert_webhook_failure(
        *,
        call_id: str,
        webhook_url: str,
        event_type: str,
        payload: Dict[str, Any],
        error_message: str,
        attempts: int,
    ) -> bool:
        """Log a webhook delivery failure for manual inspection/replay."""
        async def _do_op() -> bool:
            pool = get_pool()
            if pool is None:
                logger.warning(
                    "DB not available — cannot log webhook failure for call {}",
                    call_id,
                )
                return False

            try:
                await pool.execute(
                    """
                    INSERT INTO webhook_delivery_failures (
                        call_id, webhook_url, event_type, payload,
                        error_message, attempts, last_attempt_at
                    ) VALUES ($1::uuid, $2, $3, $4::jsonb, $5, $6, NOW())
                    """,
                    UUID(call_id),
                    webhook_url,
                    event_type,
                    json.dumps(payload, default=str),
                    error_message,
                    attempts,
                )
                logger.info(
                    "Logged webhook delivery failure for call {} (event={})",
                    call_id, event_type,
                )
                return True
            except Exception as exc:
                logger.error(
                    "Failed to log webhook failure for call {}: {}",
                    call_id, exc,
                )
                return False
                
        from db.connection import run_on_db
        return await run_on_db(_do_op())

    # ── call_cost_breakdown table ────────────────────────────────

    @staticmethod
    async def insert_cost_breakdown(
        *,
        call_id: str,
        provider: str,
        unit_type: str,
        input_quantity: Optional[int] = None,
        output_quantity: Optional[int] = None,
        cached_quantity: Optional[int] = None,
        rate_details: Dict[str, Any],
        cost_usd: Optional[float] = None,
        cost_inr: float,
    ) -> bool:
        """Insert a cost breakdown row for a service used during a call."""
        async def _do_op() -> bool:
            pool = get_pool()
            if pool is None:
                logger.warning("DB not available — skipping cost breakdown for {}", call_id)
                return False

            try:
                await pool.execute(
                    """
                    INSERT INTO call_cost_breakdown (
                        call_id, provider, unit_type, 
                        input_quantity, output_quantity, cached_quantity,
                        rate_details, cost_usd, cost_inr, created_at
                    ) VALUES (
                        $1::uuid, $2, $3, $4, $5, $6, $7::jsonb, $8, $9, NOW()
                    )
                    """,
                    UUID(call_id),
                    provider,
                    unit_type,
                    input_quantity,
                    output_quantity,
                    cached_quantity,
                    json.dumps(rate_details),
                    cost_usd,
                    cost_inr,
                )
                logger.debug(
                    "Logged cost breakdown for call {} (provider={}, cost_inr={})",
                    call_id, provider, cost_inr,
                )
                return True
            except Exception as exc:
                logger.error(
                    "Failed to log cost breakdown for call {}: {}",
                    call_id, exc,
                )
                return False
                
        from db.connection import run_on_db
        return await run_on_db(_do_op())
