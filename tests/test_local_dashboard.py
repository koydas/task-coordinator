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


def test_stale_forecast_yields_to_attempt(tmp_path):
    journal = WorkJournal(tmp_path)
    policy = WorkPolicy((), "ready", 1, 1, 30, 60)
    plan = {"issue": "a/b#30", "profile": "pilot", "actions": ["validate-spec", "implement", "verify"],
            "next": None, "reason": "Waiting · one per repository"}
    save_preview(tmp_path, policy, [], plans=[plan, dict(plan, issue="a/b#31")])
    journal.reserve("a/b#30", "a/b", workflow={"profile": "pilot", "sections": ["Goal"]})
    journal.finish(1, "prepared", "local")
    html = page(tmp_path, None)
    cards = html.split("<article")[1:]
    forecast = html.split("Workflow forecast")[1]
    assert sum("a/b#30" in card for card in cards) == 1 and "a/b#30" not in forecast
    assert html.index("<article") < html.index("Workflow forecast") < html.index("a/b#31")
    assert "1 / 3 attempts" in html and "Session limit" in html
    assert "1 already in journal" in html


def test_verified_patch_is_private_bounded_and_escaped(tmp_path):
    import hashlib

    journal = WorkJournal(tmp_path)
    journal.reserve("a/b#4", "a/b", workflow={"profile": "private", "sections": ["Goal"]})
    journal.finish(1, "prepared", "local", "/untrusted/path")
    folder = tmp_path / "attempt-1"
    folder.mkdir()
    patch = folder / "changes.patch"
    patch.write_bytes(b"+<script>privateText</script>")

    def checked(data):
        journal.review(1, "workflow_checked", {"counts": [3, 4], "binding": {
            "tree": "abc", "patch_sha256": hashlib.sha256(data).hexdigest()}})

    checked(patch.read_bytes())
    assert "privateText" not in page(tmp_path, None)
    html = page(tmp_path, None, show_patches=True)
    assert "+&lt;script&gt;privateText&lt;/script&gt;" in html
    assert "/untrusted/path" not in html and "✓ Verification" in html
    patch.write_text("changed")
    assert "Patch preview unavailable" in page(tmp_path, None, show_patches=True)
    patch.write_bytes(b"x" * 131073)
    checked(patch.read_bytes())
    assert "Patch preview unavailable" in page(tmp_path, None, show_patches=True)
    target = patch.rename(folder / "other")
    target.write_bytes(b"hidden")
    checked(target.read_bytes())
    patch.symlink_to(target)
    assert "hidden</pre>" not in page(tmp_path, None, show_patches=True)
    journal.review(1, "validation_failed", {"step": "candidate"})
    html = page(tmp_path, None, show_patches=True)
    assert "View verified patch" not in html and "○ Verification" in html


def test_dashboard_attention_first_and_budget(tmp_path):
    journal = WorkJournal(tmp_path)
    journal.reserve("a/b#4", "a/b")
    journal.finish(1, "failed", "test")
    journal.queue_retry(1, {})
    journal.reserve("a/b#7", "a/b")
    journal.finish(3, "unknown", "inspect")
    journal.reserve("other/demo#4", "other/demo")
    html = page(tmp_path, None)
    assert html.index("a/b#7") < html.index("other/demo#4") < html.index("Superseded attempt")
    assert "2 / 3 attempts" in html and "1 / 3 attempts" in html
    assert "Repositories<b>2" in html and "Queued<b>1" in html and "Running<b>1" in html


def test_superseded_draft_does_not_request_approval(tmp_path):
    journal = WorkJournal(tmp_path)
    journal.reserve("a/b#4", "a/b", workflow={"profile": "pilot", "sections": ["Goal"]})
    journal.finish(1, "prepared", "local")
    journal.review(1, "draft_checked", {"counts": [1, 1], "binding": {"tree": "abc"}})
    assert "1 awaiting approval" in page(tmp_path, None)
    journal.queue_retry(1, {})
    html = page(tmp_path, None)
    assert "0 awaiting approval" in html and "work-approve" not in html


@pytest.mark.parametrize(("tickets", "expected"), [(1, "1 ticket<"), (2, "2 tickets<")])
def test_session_limit_unit_agrees_with_count(tmp_path, tickets, expected):
    WorkJournal(tmp_path)
    save_preview(tmp_path, WorkPolicy((), "ready", 1, tickets, 30, 60), [])
    html = page(tmp_path, None)
    assert f"Session limit<b>{expected}" in html and "1 tickets" not in html


def test_global_progress_lists_current_workflow_generations(tmp_path):
    import re

    journal = WorkJournal(tmp_path)
    spec = {"profile": "pilot", "sections": ["Goal"]}
    journal.reserve("a/b#4", "a/b", workflow=spec)
    journal.finish(1, "prepared", "local")
    journal.review(1, "workflow_checked", {"counts": [1, 2], "binding": {"tree": "abc"}})
    journal.queue_retry(1, {"workflow": spec})
    journal.reserve("c/d#9", "c/d", workflow=spec)
    journal.finish(3, "prepared", "local")
    journal.review(3, "draft_checked", {"counts": [1, 1], "binding": {"tree": "def"}})
    journal.reserve("e/f#1", "e/f")
    html = page(tmp_path, None)
    overview = html.split('<section class="pipeline">')[1].split("</section>")[0]
    assert "Workflow progress · 2 current" in overview and "e/f#1" not in overview
    assert html.index('class="pipeline"') < html.index("<article")
    rows = dict(re.findall(r"<th scope=\"row\">([^<]+)</th>(.*?)</tr>", overview))
    assert set(rows) == {"a/b#4", "c/d#9"}
    marks = {issue: re.findall(r'<td class="(done|pending|na)"', cells) for issue, cells in rows.items()}
    assert marks["c/d#9"] == ["done", "done", "done", "pending"]
    assert marks["a/b#4"] == ["done", "pending", "pending", "na"]
    assert "Draft PR" in overview and "awaiting human approval" in overview


def test_global_progress_absent_without_workflow(tmp_path):
    journal = WorkJournal(tmp_path)
    journal.reserve("a/b#4", "a/b")
    assert 'class="pipeline"' not in page(tmp_path, None)


def prepared_patch(tmp_path, evidence_for, data=b"+privateText"):
    """One prepared workflow attempt with a retained patch; evidence_for(sha) builds the checked event."""
    import hashlib

    journal = WorkJournal(tmp_path)
    journal.reserve("a/b#4", "a/b", workflow={"profile": "private", "sections": ["Goal"]})
    journal.finish(1, "prepared", "local")
    folder = tmp_path / "attempt-1"
    folder.mkdir()
    (folder / "changes.patch").write_bytes(data)
    journal.review(1, "workflow_checked", evidence_for(hashlib.sha256(data).hexdigest()))
    return journal, folder


def checked_evidence(sha, **extra):
    return dict({"counts": [1, 1], "binding": {"tree": "abc", "patch_sha256": sha}}, **extra)


def test_patch_preview_for_refresh_evidence(tmp_path):
    token = "0123456789abcdef" * 2
    _, folder = prepared_patch(tmp_path, lambda sha: checked_evidence(sha, original={}, validation=token))
    refreshed = folder / f"validation-{token}"
    refreshed.mkdir()
    (refreshed / "changes.patch").write_bytes(b"+privateText")
    assert "privateText" in page(tmp_path, None, show_patches=True)
    (folder / "changes.patch").write_bytes(b"different original")  # the refreshed copy is the evidence
    assert "privateText" in page(tmp_path, None, show_patches=True)
    (refreshed / "changes.patch").write_bytes(b"tampered")
    assert "privateText" not in page(tmp_path, None, show_patches=True)
    assert "Patch preview unavailable" in page(tmp_path, None, show_patches=True)


@pytest.mark.parametrize("token", ["", "../attempt-1", "0123456789ABCDEF" * 2, "0123456789abcdef", 7, None])
def test_patch_preview_rejects_unsafe_refresh_token(tmp_path, token):
    prepared_patch(tmp_path, lambda sha: checked_evidence(sha, original={}, validation=token))
    html = page(tmp_path, None, show_patches=True)
    assert "privateText" not in html and "Patch preview unavailable" in html


def test_patch_preview_rejects_symlinked_attempt_directory(tmp_path):
    _, folder = prepared_patch(tmp_path, lambda sha: checked_evidence(sha))
    elsewhere = tmp_path / "elsewhere"
    folder.rename(elsewhere)
    folder.symlink_to(elsewhere, target_is_directory=True)
    html = page(tmp_path, None, show_patches=True)
    assert "privateText" not in html and "Patch preview unavailable" in html


@pytest.mark.parametrize(
    "evidence",
    [{}, {"counts": [1, 1]}, {"counts": [1, 1], "binding": None}, {"counts": [1, 1], "binding": "text"},
     {"counts": [1, 1], "binding": ["x"]}, ["not", "a", "mapping"], None],
    ids=["empty", "no-binding", "null-binding", "string-binding", "list-binding", "list-evidence", "null-evidence"],
)
def test_malformed_evidence_only_disables_patch_preview(tmp_path, evidence):
    """Regression: a malformed or older event used to abort the whole page with KeyError/TypeError."""
    from task_coordinator.work_dashboard import verified_patch

    journal = WorkJournal(tmp_path)
    journal.reserve("a/b#4", "a/b")
    journal.finish(1, "blocked", "Bash permission denied")
    (tmp_path / "attempt-1").mkdir()
    (tmp_path / "attempt-1" / "changes.patch").write_bytes(b"+privateText")
    assert "Patch preview unavailable" in verified_patch(tmp_path, {"id": 1}, evidence)
    journal.review(1, "validated", {} if evidence is None or isinstance(evidence, list) else evidence)
    html = page(tmp_path, None, show_patches=True)
    assert "Patch preview unavailable" in html and "privateText" not in html and "a/b#4" in html


def test_dashboard_server_patch_text_is_opt_in(tmp_path):
    prepared_patch(tmp_path, lambda sha: checked_evidence(sha))
    seen = {}
    for name, flag in (("default", False), ("patches", True)):
        with dashboard_server(tmp_path, None, "/private", show_patches=flag) as server:
            assert server.server_address[0] == "127.0.0.1"
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            client = HTTPConnection(*server.server_address, timeout=3)
            try:
                client.request("GET", "/private")
                response = client.getresponse()
                seen[name] = response.status, response.getheader("Cache-Control"), response.read().decode()
            finally:
                client.close()
                server.shutdown()
                thread.join()
    assert seen["default"][0] == seen["patches"][0] == 200
    assert "privateText" not in seen["default"][2] and "View verified patch" not in seen["default"][2]
    assert "privateText" in seen["patches"][2] and "View verified patch" in seen["patches"][2]
    assert seen["default"][1] == seen["patches"][1] == "no-store"


def test_show_patches_requires_serve(tmp_path):
    import argparse

    from task_coordinator.work import add_work_arguments, handle_work

    WorkJournal(tmp_path)
    parser = argparse.ArgumentParser()
    add_work_arguments(parser.add_subparsers(dest="command"))
    args = parser.parse_args(["work-dashboard", "--state-dir", str(tmp_path), "--show-patches"])
    with pytest.raises(SystemExit):
        handle_work(args, parser)
    assert not (tmp_path / "work-dashboard.html").exists()
