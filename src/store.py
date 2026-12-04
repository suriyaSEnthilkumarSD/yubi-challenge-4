import json
import sqlite3
from pathlib import Path
from src.models import AuditVerdict, Violation


class VerdictStore:
    """Idempotent SQLite verdict store enforcing 1 verdict per call_id and daily call caps."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute("PRAGMA synchronous=NORMAL;")
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS verdicts (
                call_id TEXT PRIMARY KEY,
                borrower_id TEXT NOT NULL,
                call_date_ist TEXT NOT NULL,
                policy_version TEXT NOT NULL,
                passed INTEGER NOT NULL,
                violations_json TEXT NOT NULL,
                audit_hash TEXT NOT NULL
            )
            """
        )
        self._conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_borrower_date
            ON verdicts (borrower_id, call_date_ist)
            """
        )
        self._conn.commit()

    def get_verdict(self, call_id: str) -> AuditVerdict | None:
        row = self._conn.execute(
            """
            SELECT call_id, policy_version, passed, violations_json, audit_hash
            FROM verdicts WHERE call_id = ?
            """,
            (call_id,),
        ).fetchone()
        if not row:
            return None
        violations = [Violation(**v) for v in json.loads(row[3])]
        return AuditVerdict(
            call_id=row[0],
            policy_version=row[1],
            passed=bool(row[2]),
            violations=violations,
            audit_hash=row[4],
        )

    def count_borrower_calls_on_date(self, borrower_id: str, call_date_ist: str) -> int:
        row = self._conn.execute(
            """
            SELECT COUNT(*) FROM verdicts
            WHERE borrower_id = ? AND call_date_ist = ?
            """,
            (borrower_id, call_date_ist),
        ).fetchone()
        return int(row[0]) if row else 0

    def save_verdict_idempotent(
        self, verdict: AuditVerdict, borrower_id: str, call_date_ist: str
    ) -> bool:
        """Inserts verdict if call_id does not exist. Returns True if inserted, False if duplicate."""
        cur = self._conn.execute(
            """
            INSERT OR IGNORE INTO verdicts
            (call_id, borrower_id, call_date_ist, policy_version, passed, violations_json, audit_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                verdict.call_id,
                borrower_id,
                call_date_ist,
                verdict.policy_version,
                int(verdict.passed),
                json.dumps([v.model_dump() for v in verdict.violations]),
                verdict.audit_hash,
            ),
        )
        self._conn.commit()
        return cur.rowcount == 1

    def total_verdicts(self) -> int:
        row = self._conn.execute("SELECT COUNT(*) FROM verdicts").fetchone()
        return int(row[0]) if row else 0

    def close(self) -> None:
        self._conn.close()