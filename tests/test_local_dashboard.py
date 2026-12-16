from http.client import HTTPConnection
from threading import Thread

import pytest

from task_coordinator.journal import SimulationJournal
from task_coordinator.local_dashboard import dashboard_server, page, save_preview
from task_coordinator.scheduling_types import Candidate, Limits
from task_coordinator.work_journal import WorkJournal
from task_coordinator.work_policy import WorkPolicy


def test_private_queue_and_evidence(tmp_path):
    journal = WorkJournal(tmp_path)
    assert "Queue and limits unavailable" in page(tmp_path, None)
    policy = WorkPolicy((), "<ready>", 1, 3, 30, 60)
    save_preview(tmp_path, policy, ["a/b#1", "a/b#2", "c/d#1", "c/d#2", "e/f#1"])
    assert (tmp_path / "work-preview.json").stat().st_mode & 0o077 == 0
    attempt = journal.reserve("a/b#1", "a/b")
    journal.finish(attempt, "unknown", "<script>", "/secret/path")
    result = page(tmp_path, None)
    for phrase in ("4 unattempted", "Blocked · unknown outcome", "Waiting · one per repository",
                   "Waiting · global capacity", "Eligible for a new batch", "&lt;ready&gt;", "&lt;script&gt;"):
        assert phrase in result
    assert "/secret/path" not in result and "<script>" not in result
    tmp_path.chmod(0o755)
    with pytest.raises(ValueError, match="private"):
        page(tmp_path, None)


def test_read_only_journals(tmp_path):
    journal = WorkJournal(tmp_path)
    journal.reserve("r/x#1", "r/x")
    path = tmp_path / "sim ?#.db"
    sim = SimulationJournal(path)
    sim.reserve(Candidate("github", "a/b#4", "a/b", "rule", "build", "ready"), Limits(), 1)
    before = journal.path.read_bytes(), path.read_bytes()
    result = page(tmp_path, path)
    assert "1 recorded running" in result and "Simulation only · 0 active leases" in result
    assert "expired · pending recovery" in result
    assert before == (journal.path.read_bytes(), path.read_bytes())


def test_loopback_refresh_and_access(tmp_path):
    journal = WorkJournal(tmp_path)
    with dashboard_server(tmp_path, None, "/private") as server:
        assert server.server_address[0] == "127.0.0.1"
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def request(method="GET", path="/private", headers=None):
            client = HTTPConnection(*server.server_address, timeout=3)
            try:
                client.request(method, path, headers=headers or {})
                response = client.getresponse()
                if response.status == 200:
                    assert response.getheader("Cache-Control") == "no-store"
                return response.status, response.read()
            finally:
                client.close()

        try:
            assert request(path="/")[0] == 404
            assert request(headers={"Host": "other.invalid"})[0] == 404
            assert request("POST")[0] == 501
            assert b"0 recorded running" in request()[1]
            journal.reserve("r/x#1", "r/x")
            assert b"1 recorded running" in request()[1]
            (tmp_path / "work-preview.json").write_text("{")
            assert request()[0] == 503
        finally:
            server.shutdown()
            thread.join()


def test_legacy_attempts_without_reviews(tmp_path):
    import sqlite3
    from contextlib import closing

    from task_coordinator.work_journal import SCHEMA

    path = tmp_path / "work.sqlite"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(SCHEMA)
        db.execute("INSERT INTO work_attempts(issue,target,state,started) VALUES ('a/b#1','a/b','prepared',1)")
    before = path.read_bytes()
    assert "a/b#1" in page(tmp_path, None)
    assert path.read_bytes() == before


def test_cancel_requires_opt_in_secret_origin_and_pending_state(tmp_path):
    import re

    journal = WorkJournal(tmp_path)
    journal.reserve("a/b#1", "a/b")
    journal.finish(1, "failed", "error")
    journal.queue_retry(1, {})
    assert "Cancel queued retry" not in page(tmp_path, None)
    with dashboard_server(tmp_path, None, "/private", allow_cancel=True) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        origin = f"http://127.0.0.1:{server.server_port}"

        def request(path, method="GET", source=origin):
            client = HTTPConnection(*server.server_address, timeout=3)
            try:
                client.request(method, path, body="attempt=2" if method == "POST" else None,
                               headers={"Origin": source, "Content-Type": "application/x-www-form-urlencoded"})
                response = client.getresponse()
                return response.status, response.read().decode()
            finally:
                client.close()

        try:
            status, body = request("/private")
            assert status == 200 and "Cancel queued retry" in body
            action = re.search('action="([^"]+)"', body)[1]
            assert request(action)[0] == 404
            assert request(action, "POST", "https://example.org")[0] == 403
            assert request("/private", "POST")[0] == 403
            assert journal.history()[1]["state"] == "queued"
            assert request(action, "POST")[0] == 303
            assert request(action, "POST")[0] == 409
            assert journal.history()[1]["state"] == "cancelled"
        finally:
            server.shutdown()
            thread.join()
