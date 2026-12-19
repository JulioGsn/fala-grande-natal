"""Persistência SQLite local da trilha de auditoria ('humano no circuito')."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from app.models.schemas import DecisionAuditEntry


class AuditStore:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS decision_audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    recommendation_id TEXT NOT NULL,
                    tenant TEXT NOT NULL,
                    decision TEXT NOT NULL,
                    citizen_response TEXT,
                    rejection_reason TEXT,
                    reviewed_by TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL,
                    orion_status_code INTEGER NOT NULL
                )
                """
            )
            conn.commit()

    def record_decision(
        self,
        *,
        recommendation_id: str,
        tenant: str,
        decision: str,
        citizen_response: str | None,
        rejection_reason: str | None,
        reviewed_by: str,
        reviewed_at: str,
        orion_status_code: int,
    ) -> int:
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO decision_audit (
                    recommendation_id, tenant, decision, citizen_response,
                    rejection_reason, reviewed_by, reviewed_at, orion_status_code
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    recommendation_id,
                    tenant,
                    decision,
                    citizen_response,
                    rejection_reason,
                    reviewed_by,
                    reviewed_at,
                    orion_status_code,
                ),
            )
            conn.commit()
            return int(cursor.lastrowid)

    def list_recent(self, limit: int = 50) -> list[DecisionAuditEntry]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, recommendation_id, tenant, decision, citizen_response,
                       rejection_reason, reviewed_by, reviewed_at, orion_status_code
                FROM decision_audit
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()

        return [
            DecisionAuditEntry(
                id=int(row["id"]),
                recommendationId=str(row["recommendation_id"]),
                tenant=str(row["tenant"]),
                decision=row["decision"],
                citizenResponse=row["citizen_response"],
                rejectionReason=row["rejection_reason"],
                reviewedBy=str(row["reviewed_by"]),
                reviewedAt=str(row["reviewed_at"]),
                orionStatusCode=int(row["orion_status_code"]),
            )
            for row in rows
        ]
