"""SQLite journal for simulated reservations only; no external action execution."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from task_coordinator.scheduling_types import Candidate, Decision, Limits

SCHEMA = """
CREATE TABLE simulation_attempts (
    id INTEGER PRIMARY KEY,
    operation_key TEXT NOT NULL,
    source TEXT NOT NULL,
    work_item TEXT NOT NULL,
    target TEXT NOT NULL,
    rule TEXT NOT NULL,
    action TEXT NOT NULL,
    activation TEXT NOT NULL,
    attempt_number INTEGER NOT NULL CHECK(attempt_number > 0),
    attempt_limit INTEGER NOT NULL CHECK(attempt_limit > 0),
    state TEXT NOT NULL CHECK(state IN ('reserved', 'simulated_success', 'lease_expired')),
    created_at INTEGER NOT NULL,
    lease_until INTEGER NOT NULL,
    finished_at INTEGER,
    UNIQUE(operation_key, attempt_number)
);
"""


class SimulationJournal:
    """Single SQLite file; each reservation and completion is transactional."""

    def __init__(self, path: Path):
        if str(path) == ":memory:":
            raise ValueError("Use a durable SQLite file for the simulation journal")
        self.path = path
        with self.transaction() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            tables = db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            names = {row[0] for row in tables}
            if version == 0 and not names:
                db.execute(SCHEMA)
                db.execute("PRAGMA user_version=1")
            elif version != 1 or names != {"simulation_attempts"}:
                raise ValueError("Not a supported Task Coordinator simulation journal")

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def _expire(db: sqlite3.Connection, now: int) -> None:
        # Only simulated leases can be rearmed this way. Real effects require reconciliation.
        db.execute(
            "UPDATE simulation_attempts SET state='lease_expired', finished_at=? "
            "WHERE state='reserved' AND lease_until<=?", (now, now),
        )

    @staticmethod
    def _skip(candidate: Candidate, reason: str) -> Decision:
        return Decision(candidate.source, candidate.work_item, candidate.target, candidate.action, reason)

    @staticmethod
    def _capacity(db: sqlite3.Connection, candidate: Candidate, limits: Limits) -> str | None:
        active = "FROM simulation_attempts WHERE state='reserved'"
        if db.execute(f"SELECT COUNT(*) {active} AND source=? AND work_item=?",
                      (candidate.source, candidate.work_item)).fetchone()[0]:
            return "work_item_active"
        if db.execute(f"SELECT COUNT(*) {active}").fetchone()[0] >= limits.max_active:
            return "global_capacity"
        if db.execute(f"SELECT COUNT(*) {active} AND target=?", (candidate.target,)).fetchone()[0] >= (
            limits.max_per_target
        ):
            return "target_capacity"
        return None

    def reserve(self, candidate: Candidate, limits: Limits, now: int) -> Decision:
        """Deduplicate, check capacity and persist a lease in one transaction."""
        with self.transaction() as db:
            self._expire(db, now)
            last = db.execute(
                "SELECT state, attempt_number, attempt_limit FROM simulation_attempts "
                "WHERE operation_key=? ORDER BY attempt_number DESC LIMIT 1", (candidate.key,),
            ).fetchone()
            attempts = last["attempt_number"] if last else 0
            budget = min(last["attempt_limit"], limits.max_attempts) if last else limits.max_attempts
            if last and last["state"] == "simulated_success":
                return self._skip(candidate, "already_simulated")
            if last and last["state"] == "reserved":
                return self._skip(candidate, "already_reserved")
            if attempts >= budget:
                return self._skip(candidate, "attempt_limit")
            reason = self._capacity(db, candidate, limits)
            if reason:
                return self._skip(candidate, reason)
            cursor = db.execute(
                "INSERT INTO simulation_attempts (operation_key, source, work_item, target, rule, action, activation, "
                "attempt_number, attempt_limit, state, created_at, lease_until) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, "
                "'reserved', ?, ?)",
                (candidate.key, candidate.source, candidate.work_item, candidate.target, candidate.rule,
                 candidate.action, candidate.activation, attempts + 1, budget, now, now + limits.lease_seconds),
            )
            return Decision(candidate.source, candidate.work_item, candidate.target, candidate.action,
                            "reserved", "reserved", cursor.lastrowid, attempts + 1)

    def finish(self, attempt_id: int, now: int) -> bool:
        """Complete a current simulated lease; an expired or already completed lease cannot finish."""
        with self.transaction() as db:
            self._expire(db, now)
            cursor = db.execute(
                "UPDATE simulation_attempts SET state='simulated_success', finished_at=? "
                "WHERE id=? AND state='reserved'", (now, attempt_id),
            )
            return cursor.rowcount == 1

    def history(self) -> list[dict]:
        """Local audit history, never automatically published."""
        with self.transaction() as db:
            return [dict(r) for r in db.execute("SELECT * FROM simulation_attempts ORDER BY id")]
