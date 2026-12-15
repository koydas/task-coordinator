"""Real work journal, deliberately separate from simulated leases."""
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS work_attempts (
    id INTEGER PRIMARY KEY,
    issue TEXT NOT NULL UNIQUE,
    target TEXT NOT NULL,
    state TEXT NOT NULL,
    started INTEGER NOT NULL,
    finished INTEGER,
    detail TEXT,
    artifact TEXT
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
            yield

    def reserve(self, issue: str, target: str) -> int | None:
        """One attempt per issue, regardless of rule/config changes; unknown blocks target."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM work_attempts WHERE target=? AND state IN ('running','unknown')",
                          (target,)).fetchone():
                return None
            result = db.execute("INSERT OR IGNORE INTO work_attempts(issue,target,state,started) "
                                "VALUES (?,?,'running',?)", (issue, target, int(time.time())))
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

    def history(self) -> list[dict]:
        with self.connect() as db:
            return [dict(row) for row in db.execute("SELECT * FROM work_attempts ORDER BY id")]
