from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

from .models import AuditLogEntry


class AuditLogger:
    """SQLite-backed compliance audit log for RM advisory queries."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS advisory_audit (
                    audit_id TEXT PRIMARY KEY,
                    timestamp TEXT NOT NULL,
                    query TEXT NOT NULL,
                    client_risk_profile TEXT,
                    category_filter TEXT,
                    grounding_status TEXT NOT NULL,
                    confidence_score REAL NOT NULL,
                    synthesis_mode_used TEXT NOT NULL,
                    cited_docs_json TEXT NOT NULL,
                    archive_warning_count INTEGER NOT NULL,
                    compliance_flag_codes_json TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def log(self, entry: AuditLogEntry) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO advisory_audit (
                    audit_id, timestamp, query, client_risk_profile, category_filter,
                    grounding_status, confidence_score, synthesis_mode_used,
                    cited_docs_json, archive_warning_count, compliance_flag_codes_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entry.audit_id,
                    entry.timestamp.isoformat(),
                    entry.query,
                    entry.client_risk_profile,
                    entry.category_filter,
                    entry.grounding_status,
                    entry.confidence_score,
                    entry.synthesis_mode_used,
                    json.dumps(entry.cited_docs),
                    entry.archive_warning_count,
                    json.dumps(entry.compliance_flag_codes),
                ),
            )
            conn.commit()

    def list_recent(self, limit: int = 50) -> list[AuditLogEntry]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT audit_id, timestamp, query, client_risk_profile, category_filter,
                       grounding_status, confidence_score, synthesis_mode_used,
                       cited_docs_json, archive_warning_count, compliance_flag_codes_json
                FROM advisory_audit
                ORDER BY timestamp DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()

        return [
            AuditLogEntry(
                audit_id=row[0],
                timestamp=datetime.fromisoformat(row[1]),
                query=row[2],
                client_risk_profile=row[3],
                category_filter=row[4],
                grounding_status=row[5],
                confidence_score=row[6],
                synthesis_mode_used=row[7],
                cited_docs=json.loads(row[8]),
                archive_warning_count=row[9],
                compliance_flag_codes=json.loads(row[10]),
            )
            for row in rows
        ]
