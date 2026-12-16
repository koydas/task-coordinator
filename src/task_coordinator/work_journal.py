"""Real work journal, deliberately separate from simulated leases."""
import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS work_attempts (
    id INTEGER PRIMARY KEY,
    issue TEXT NOT NULL,
    target TEXT NOT NULL,
    state TEXT NOT NULL,
    started INTEGER NOT NULL,
    finished INTEGER,
    detail TEXT,
    artifact TEXT,
    generation INTEGER NOT NULL DEFAULT 1,
    UNIQUE(issue, generation)
)
"""


class WorkJournal:
    def __init__(self, root: Path):
        self.root = root
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if root.is_symlink() or root.stat().st_mode & 0o077:
            raise ValueError("Work state directory must be private (chmod 700)")
        self.path = root / "work.sqlite"
        with self.connect() as db:
            db.execute(SCHEMA)
            db.execute("""CREATE TABLE IF NOT EXISTS work_reviews (
                id INTEGER PRIMARY KEY, attempt INTEGER NOT NULL, recorded INTEGER NOT NULL,
                phase TEXT NOT NULL, evidence TEXT NOT NULL)""")

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            yield db
            db.commit()
        finally:
            db.close()

    @contextmanager
    def session(self):
        """A single coordinator per state directory; stale effects require inspection."""
        try:
            import fcntl
        except ImportError as exc:
            raise ValueError("Real work sessions require a POSIX host (macOS/Linux)") from exc
        with (self.root / "session.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise ValueError("A work session is already running for this state directory") from exc
            with self.connect() as db:
                db.execute("UPDATE work_attempts SET state='unknown', detail='interrupted session', finished=? "
                           "WHERE state='running'", (int(time.time()),))
                db.execute("""INSERT INTO work_reviews(attempt,recorded,phase,evidence)
                    SELECT attempt,?, 'interrupted','{}' FROM work_reviews
                    WHERE phase='validating' AND id IN (SELECT MAX(id) FROM work_reviews GROUP BY attempt)""",
                           (int(time.time()),))
            yield

    def reserve(self, issue: str, target: str, *, workflow: dict | None = None) -> int | None:
        """Discovery may create only the first generation. Unknown outcomes block the target."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM work_attempts WHERE target=? AND state IN ('running','unknown')",
                          (target,)).fetchone():
                return None
            if db.execute("SELECT 1 FROM work_attempts WHERE issue=?", (issue,)).fetchone():
                return None
            result = db.execute("INSERT OR IGNORE INTO work_attempts(issue,target,state,started) "
                                "VALUES (?,?,'running',?)", (issue, target, int(time.time())))
            if result.rowcount and workflow is not None:
                db.execute("INSERT INTO work_reviews(attempt,recorded,phase,evidence) VALUES (?,?,?,?)",
                           (result.lastrowid, int(time.time()), "spec_passed", json.dumps({"workflow": workflow})))
            return result.lastrowid if result.rowcount else None

    def finish(self, attempt: int, state: str, detail: str, artifact: str | None = None) -> None:
        if state not in {"prepared", "draft_pr", "blocked", "failed", "unknown", "no_changes"}:
            raise ValueError("Invalid terminal work outcome")
        with self.connect() as db:
            result = db.execute("UPDATE work_attempts SET state=?,detail=?,artifact=?,finished=? "
                                "WHERE id=? AND state='running'",
                                (state, detail, artifact, int(time.time()), attempt))
            if result.rowcount != 1:
                raise ValueError("Work attempt was not running")

    def review(self, attempt: int, phase: str, evidence: dict) -> None:
        """Append evidence under the session lock. Reserve publication before any remote write."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if phase == "approved":
                result = db.execute("""UPDATE work_attempts SET state='running', finished=NULL
                    WHERE id=? AND state='blocked' AND NOT EXISTS (
                        SELECT 1 FROM work_attempts other WHERE other.target=work_attempts.target
                        AND other.state IN ('running','unknown'))""", (attempt,))
                if result.rowcount != 1:
                    raise ValueError("Attempt or target is unavailable for publication")
            db.execute("INSERT INTO work_reviews(attempt,recorded,phase,evidence) VALUES (?,?,?,?)",
                       (attempt, int(time.time()), phase, json.dumps(evidence)))

    def queue_retry(self, attempt: int, evidence: dict) -> int:
        """Keep legacy IDs and all review links. Upgrade uniqueness only on explicit rearm."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT * FROM work_attempts WHERE id=?", (attempt,)).fetchone()
            if not old or old["state"] not in {"prepared", "failed", "no_changes", "cancelled", "no_effect"}:
                raise ValueError("Attempt cannot be rearmed")
            latest, count = db.execute("SELECT MAX(id), COUNT(*) FROM work_attempts WHERE issue=?",
                                       (old["issue"],)).fetchone()
            if latest != attempt or count >= 3:
                raise ValueError("Superseded attempt or retry budget exhausted")
            if db.execute("SELECT 1 FROM work_attempts WHERE target=? AND state IN ('running','unknown')",
                          (old["target"],)).fetchone():
                raise ValueError("Target unavailable")
            if "generation" not in {r["name"] for r in db.execute("PRAGMA table_info(work_attempts)")}:
                db.execute("ALTER TABLE work_attempts RENAME TO work_v1")
                db.execute(SCHEMA)
                db.execute("INSERT INTO work_attempts SELECT *,1 FROM work_v1")
                db.execute("DROP TABLE work_v1")
            now = int(time.time())
            new = db.execute("INSERT INTO work_attempts(issue,target,state,started,generation) "
                             "VALUES (?,?,'queued',?,?)", (old["issue"], old["target"], now, count + 1)).lastrowid
            db.execute("INSERT INTO work_reviews(attempt,recorded,phase,evidence) VALUES (?,?,'rearmed',?)",
                       (new, now, json.dumps(dict(evidence, previous=attempt))))
            return new

    def cancel(self, attempt: int) -> None:
        self.change(attempt, "queued", "cancelled", "cancelled", {}, "Operator cancelled before dispatch")

    def change(self, attempt: int, expected: str, state: str, phase: str, evidence: dict,
               detail: str, artifact: str | None = None) -> None:
        """Atomically record the operator decision and compare the expected state."""
        allowed = {"queued": {"running", "cancelled"}, "unknown": {"draft_pr", "no_effect", "labelled"},
                   "prepared": {"running"}, "running": {"labelled"}}
        if state not in allowed.get(expected, set()):
            raise ValueError("Unsupported operator transition")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            now = int(time.time())
            if state == "running" and db.execute(
                "SELECT 1 FROM work_attempts WHERE target=(SELECT target FROM work_attempts WHERE id=?) "
                "AND state IN ('running','unknown')", (attempt,)
            ).fetchone():
                raise ValueError("Target unavailable")
            result = db.execute("UPDATE work_attempts SET state=?,detail=?,finished=?,artifact=COALESCE(?,artifact) "
                                "WHERE id=? AND state=?", (state, detail, None if state == "running" else now,
                                                          artifact, attempt, expected))
            if result.rowcount != 1:
                raise ValueError("Attempt state changed")
            db.execute("INSERT INTO work_reviews(attempt,recorded,phase,evidence) VALUES (?,?,?,?)",
                       (attempt, now, phase, json.dumps(evidence)))

    def history(self) -> list[dict]:
        with self.connect() as db:
            return read_history(db)


def read_history(db: sqlite3.Connection) -> list[dict]:
    """Read attempts and review events in the same snapshot."""
    db.execute("BEGIN")
    rows = {row["id"]: dict(row) for row in db.execute("SELECT * FROM work_attempts ORDER BY id")}
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='work_reviews'").fetchone():
        return list(rows.values())  # Journals created before review tracking.
    for event in db.execute("SELECT * FROM work_reviews ORDER BY id"):
        rows[event["attempt"]].setdefault("reviews", []).append({
            "phase": event["phase"], "recorded": event["recorded"], "evidence": json.loads(event["evidence"])
        })
    return list(rows.values())
