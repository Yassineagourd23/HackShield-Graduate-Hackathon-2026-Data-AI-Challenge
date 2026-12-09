"""Local SQLite persistence for processed claims, audit trails, and adjuster overrides (+ optional Supabase)."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import settings
from app.schemas import FullPipelineResult, HumanOverrideRequest


class ClaimStorage:
    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or settings.sqlite_db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS claim_runs (
                    claim_id TEXT PRIMARY KEY,
                    updated_at TEXT NOT NULL,
                    decision TEXT NOT NULL,
                    route TEXT NOT NULL,
                    fraud_score REAL NOT NULL,
                    latency_ms REAL NOT NULL,
                    needs_human_review INTEGER NOT NULL,
                    payload_json TEXT NOT NULL,
                    override_json TEXT
                )
                """
            )
            conn.commit()

    def save_result(self, result: FullPipelineResult) -> None:
        now = datetime.now(timezone.utc).isoformat()
        payload = result.model_dump_json()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO claim_runs (
                    claim_id, updated_at, decision, route, fraud_score,
                    latency_ms, needs_human_review, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(claim_id) DO UPDATE SET
                    updated_at=excluded.updated_at,
                    decision=excluded.decision,
                    route=excluded.route,
                    fraud_score=excluded.fraud_score,
                    latency_ms=excluded.latency_ms,
                    needs_human_review=excluded.needs_human_review,
                    payload_json=excluded.payload_json
                """,
                (
                    result.claim_id,
                    now,
                    result.decision.decision,
                    result.decision.route,
                    result.decision.fraud_score,
                    result.total_latency_ms,
                    1 if result.decision.needs_human_review else 0,
                    payload,
                ),
            )
            conn.commit()

    def get_result(self, claim_id: str) -> FullPipelineResult | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json, override_json FROM claim_runs WHERE claim_id = ?",
                (claim_id,),
            ).fetchone()
        if not row:
            return None
        res = FullPipelineResult.model_validate_json(row["payload_json"])
        if row["override_json"]:
            res.decision.human_override = json.loads(row["override_json"])
        return res

    def list_runs(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT claim_id, updated_at, decision, route, fraud_score,
                       latency_ms, needs_human_review, override_json
                FROM claim_runs
                ORDER BY updated_at DESC
                """
            ).fetchall()
        out = []
        for r in rows:
            out.append(
                {
                    "claim_id": r["claim_id"],
                    "updated_at": r["updated_at"],
                    "decision": r["decision"],
                    "route": r["route"],
                    "fraud_score": r["fraud_score"],
                    "latency_ms": r["latency_ms"],
                    "needs_human_review": bool(r["needs_human_review"]),
                    "human_override": json.loads(r["override_json"]) if r["override_json"] else None,
                }
            )
        return out

    def save_override(self, claim_id: str, req: HumanOverrideRequest) -> FullPipelineResult | None:
        existing = self.get_result(claim_id)
        if existing is None:
            return None
        override_payload = {
            "reviewer_name": req.reviewer_name,
            "final_decision": req.final_decision,
            "approved_amount_eur": req.approved_amount_eur,
            "notes": req.notes,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        existing.decision.human_override = override_payload
        with self._connect() as conn:
            conn.execute(
                "UPDATE claim_runs SET override_json = ?, updated_at = ? WHERE claim_id = ?",
                (json.dumps(override_payload), override_payload["timestamp"], claim_id),
            )
            conn.commit()
        return existing
