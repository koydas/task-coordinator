"""Recovery uses a local Git index and real pytest, never a provider or a model."""
import argparse
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from task_coordinator.work import add_work_arguments, plan
from task_coordinator.work_adapter import Outcome, WorkError, input_digest, stage_patch
from task_coordinator.work_dashboard import render_work, write_work_dashboard
from task_coordinator.work_journal import WorkJournal
from task_coordinator.work_policy import Target, WorkPolicy
from task_coordinator.work_review import approve, validate


class ReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.journal = WorkJournal(Path(temp.name) / "state")
        self.target = Target("owner/demo", ("docs/",))
        self.policy = WorkPolicy((self.target,), "ai-ready", 1, 1, 60, 60)
        self.issue = {"number": 13, "title": "Design", "body": "Write plan", "state": "open",
                      "labels": [{"name": "ai-ready"}]}
        self.key = "owner/demo#13"
        self.journal.reserve(self.key, self.target.repository)
        self.root = self.journal.root / "attempt-1"
        self.repo = self.root / "trusted"
        self.repo.mkdir(parents=True)
        self.git("init", "-q", "-b", "main")
        (self.repo / "test_links.py").write_text(
            "from pathlib import Path\ndef test_links():\n"
            "    assert all('missing' not in f.read_text() for f in Path('docs').glob('*.md'))\n")
        self.git("add", ".")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD")
        intent = {"target": self.target.repository, "issue": 13, "base": "main", "base_sha": self.base,
                  "input_digest": input_digest(self.issue), "publish": True, "branch": "task-coordinator/issue-13"}
        (self.root / "intent.json").write_text(json.dumps(intent))
        (self.root / "agent.log").write_text(json.dumps({
            "type": "result", "subtype": "success", "is_error": False,
            "permission_denials": [{"tool_name": "Bash", "tool_input": {"command": "private command"}}]}))
        self.artifact = self.root / "changes.patch"
        self.stage("plan")
        self.journal.finish(1, "blocked",
                            "Bash permission denied; local patch only. Review agent.log and verify checks manually",
                            str(self.artifact))

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.repo, text=True).strip()

    def stage(self, content):
        workspace = self.root / "workspace"
        (workspace / "docs").mkdir(parents=True, exist_ok=True)
        (workspace / "test_links.py").write_bytes((self.repo / "test_links.py").read_bytes())
        (workspace / "docs/plan.md").write_text(content)
        self.artifact.write_bytes(stage_patch(self.repo, workspace, self.target))

    def validate(self):
        return validate(self.journal, 1, self.policy, Path(sys.executable), ["test_links.py"])

    def test_markdown_blocks_validation_even_when_suite_would_pass(self):
        self.stage("[broken](absent.md)")
        with self.assertRaisesRegex(WorkError, "Markdown"):
            self.validate()
        page = render_work(self.journal.history())
        self.assertIn("Independent Markdown check · checked 1 · 1 broken", page)
        self.assertIn("Validation failed · Markdown", page)

    def test_blocked_patch_reaches_human_review_without_dispatch(self):
        with patch("task_coordinator.work_adapter.run_claude") as agent:
            evidence = self.validate()
            agent.assert_not_called()
        self.assertEqual(evidence["counts"], [1, 1])
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)
        self.assertEqual(plan([(self.target, self.key)], self.journal), [])
        self.assertEqual(self.journal.history()[0]["state"], "blocked")

    def test_dashboard_reports_denial_without_exposing_private_trace(self):
        page = render_work(self.journal.history())
        self.assertIn("Bash permission denied", page)
        self.assertIn("blocked", page)
        self.assertNotIn("private command", page)
        self.assertNotIn(str(self.root), page)

    def fast_validation(self):
        with patch("task_coordinator.work_review.run_suite", return_value=Counter({"test_links": 1})):
            return self.validate()["validation"]

    def test_failed_revalidation_revokes_old_evidence_and_shows_dashboard_error(self):
        token = self.fast_validation()
        self.stage("missing")
        with self.assertRaisesRegex(WorkError, "candidate"):
            self.validate()
        page = render_work(self.journal.history())
        self.assertIn("Validation failed · candidate", page)
        self.assertIn("Publication remains disabled", page)
        with self.assertRaisesRegex(WorkError, "latest"):
            approve(self.journal, 1, self.policy, token)

    def test_baseline_failure_and_lost_test_cannot_pass(self):
        with patch("task_coordinator.work_review.run_suite", side_effect=WorkError("failed")) as suite:
            with self.assertRaisesRegex(WorkError, "baseline"):
                self.validate()
            suite.assert_called_once()
        cases = [Counter({"original": 1}), Counter({"replacement": 2})]
        with (patch("task_coordinator.work_review.run_suite", side_effect=cases),
              self.assertRaisesRegex(WorkError, "candidate")):
            self.validate()

    def test_approve_exact_tree_once_and_check_dashboard(self):
        token = self.fast_validation()
        self.assertIn("Awaiting human approval", render_work(self.journal.history()))
        (self.root / "workspace/docs/plan.md").write_text("unreviewed edit")
        identity = ["-c", "user.name=Human", "-c", "user.email=user@example.com"]
        with (
            patch("task_coordinator.work_review.git_identity", return_value=identity),
            patch("task_coordinator.work_review.gh", return_value=b"main"),
            patch("task_coordinator.work_adapter.fetch_issue", return_value=self.issue),
            patch("task_coordinator.work_adapter.git", side_effect=[f"{self.base}\trefs/heads/main".encode(), b""]) as git,
            patch("task_coordinator.work_adapter.gh", return_value=b"https://github.com/owner/demo/pull/14") as gh,
            patch("task_coordinator.work_adapter.run_claude") as agent,
        ):
            result = approve(self.journal, 1, self.policy, token)
            self.assertEqual(result.state, "draft_pr")
            args = gh.call_args.args[0]
            self.assertIn("--draft", args)
            self.assertEqual(args[args.index("--title") + 1], "docs: Design (#13)")
            body = args[args.index("--body") + 1]
            self.assertIn("docs/plan.md", body)
            self.assertIn("1 passed on the candidate", body)
            self.assertNotIn("private command", body)
            self.assertNotIn(token, body)
            pushed = git.call_args.args[0]
            self.assertIn("--force-with-lease=refs/heads/task-coordinator/issue-13:", pushed)
            commit = pushed[-1].split(":")[0]
            self.assertEqual(self.git("show", f"{commit}:docs/plan.md"), "plan")
            self.assertEqual(self.git("rev-parse", f"{commit}^"), self.base)
            with self.assertRaises(WorkError):
                approve(self.journal, 1, self.policy, token)
            gh.assert_called_once()
            agent.assert_not_called()
        page = render_work(self.journal.history())
        self.assertIn("Draft created", page)
        self.assertIn("0 requiring attention", page)

    def test_no_approval_on_wrong_id_changed_patch_or_policy(self):
        token = self.fast_validation()
        with patch("task_coordinator.work_review.gh") as gh:
            with self.assertRaises(WorkError):
                approve(self.journal, 1, self.policy, "wrong")
            with self.assertRaises(WorkError):
                approve(self.journal, 1, replace(self.policy, ready_label="changed"), token)
            with self.assertRaises(WorkError):
                approve(self.journal, 1, self.policy, token)
            token = self.fast_validation()
            self.stage("new scoped content")
            with self.assertRaises(WorkError):
                approve(self.journal, 1, self.policy, token)
            token = self.fast_validation()
            self.artifact.write_text("modified")
            with self.assertRaises(WorkError):
                approve(self.journal, 1, self.policy, token)
            gh.assert_not_called()

    def test_reject_non_bash_trace_and_revoked_path(self):
        with patch("task_coordinator.work_review.run_suite") as suite:
            policy = replace(self.policy, targets=(Target(self.target.repository, ("src/",)),))
            with self.assertRaisesRegex(WorkError, "scope"):
                validate(self.journal, 1, policy, Path(sys.executable), ["test_links.py"])
            trace = self.root / "agent.log"
            trace.write_text(trace.read_text().replace("Bash", "Write"))
            with self.assertRaisesRegex(WorkError, "scope"):
                self.validate()
            suite.assert_not_called()

    def test_uncertain_push_blocks_target_and_forbids_replay(self):
        token = self.fast_validation()
        with (
            patch("task_coordinator.work_review.gh", return_value=b"main"),
            patch("task_coordinator.work_review.git_identity",
                  return_value=["-c", "user.name=Test", "-c", "user.email=test@example.com"]),
            patch("task_coordinator.work_review.publish_draft", return_value=Outcome("unknown", "inspect")) as publish,
        ):
            self.assertEqual(approve(self.journal, 1, self.policy, token).state, "unknown")
            with self.assertRaises(WorkError):
                approve(self.journal, 1, self.policy, token)
            publish.assert_called_once()
        self.assertIsNone(self.journal.reserve("owner/demo#14", self.target.repository))

    def test_explicit_publish_flag_required(self):
        parser = argparse.ArgumentParser()
        add_work_arguments(parser.add_subparsers())
        args = ["work-approve", "--attempt", "1", "--validation", "id"]
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            parser.parse_args(args)
        self.assertTrue(parser.parse_args(args + ["--publish"]).publish)

    def test_dashboard_snapshot_is_private_and_escapes_issue_text(self):
        rows = self.journal.history()
        rows[0]["issue"] = "<script>alert(1)</script>"
        path = write_work_dashboard(self.journal.root, rows)
        self.assertEqual(path.parent, self.journal.root)
        self.assertEqual(path.stat().st_mode & 0o077, 0)
        page = path.read_text()
        self.assertIn("&lt;script&gt;", page)
        self.assertNotIn("<script>", page)
        self.assertNotIn("changes.patch", page)
        self.assertIn("1 requiring attention", page)

    def test_moved_default_branch_invalidates_approval(self):
        token = self.fast_validation()
        with (patch("task_coordinator.work_review.gh", return_value=b"new-default"),
              patch("task_coordinator.work_review.publish_draft") as publish,
              self.assertRaisesRegex(WorkError, "Default branch")):
            approve(self.journal, 1, self.policy, token)
        publish.assert_not_called()
        self.assertEqual(self.journal.history()[0]["reviews"][-1]["phase"], "invalidated")

    def test_interrupted_approval_never_retries(self):
        token = self.fast_validation()
        with self.journal.session():
            self.journal.review(1, "approved", {"validation": token})
        with self.assertRaises(WorkError):
            approve(self.journal, 1, self.policy, token)
        self.assertEqual(self.journal.history()[0]["state"], "unknown")
        self.assertEqual(plan([(self.target, "owner/demo#22")], self.journal), [])

    def test_reject_local_only_and_unrelated_blocks(self):
        for state, detail in (("prepared", "local only"), ("blocked", "Issue changed"), ("unknown", "uncertain")):
            with self.journal.connect() as db:
                db.execute("UPDATE work_attempts SET state=?, detail=?", (state, detail))
            with self.assertRaisesRegex(WorkError, "Only a publication"):
                self.validate()

    def test_selected_test_paths_cannot_escape_snapshot(self):
        with (patch("task_coordinator.work_review.run_suite") as suite,
              self.assertRaisesRegex(WorkError, "scope")):
            validate(self.journal, 1, self.policy, Path(sys.executable), ["../external.py"])
        suite.assert_not_called()

    def test_zero_exit_alone_is_insufficient(self):
        from task_coordinator.work_review import passing_cases
        report = self.root / "test.xml"
        for content in ("", "<testsuite/>", "<testcase/>", "<testcase name='link'><skipped/></testcase>",
                        "<testcase name='link'><failure/></testcase>"):
            report.write_text(f"<testsuites>{content}</testsuites>")
            with self.assertRaises(WorkError):
                passing_cases(report)

    def test_live_ticket_changed_never_pushes(self):
        token = self.fast_validation()
        with (
            patch("task_coordinator.work_review.gh", return_value=b"main"),
            patch("task_coordinator.work_review.git_identity",
                  return_value=["-c", "user.name=Test", "-c", "user.email=test@example.com"]),
            patch("task_coordinator.work_adapter.fetch_issue", return_value={**self.issue, "body": "changed"}),
            patch("task_coordinator.work_adapter.git") as remote,
        ):
            result = approve(self.journal, 1, self.policy, token)
            self.assertEqual(result.state, "blocked")
            remote.assert_not_called()
            with self.assertRaises(WorkError):
                approve(self.journal, 1, self.policy, token)

    def test_private_attempt_is_absent_from_public_dashboard(self):
        from task_coordinator.dashboard import render_dashboard
        self.fast_validation()
        page = render_dashboard({"issues_scanned": 0, "results": []}, "2026-12-15T13:00:00")
        for private in (self.key, "Bash permission denied", "Awaiting human approval", "private command"):
            self.assertNotIn(private, page)
        self.assertIn(self.key, render_work(self.journal.history()))

    def moved_attempt(self):
        token = self.fast_validation()
        with (
            patch("task_coordinator.work_review.gh", return_value=b"main"),
            patch("task_coordinator.work_review.git_identity",
                  return_value=["-c", "user.name=Test", "-c", "user.email=test@example.com"]),
            patch("task_coordinator.work_adapter.fetch_issue", return_value=self.issue),
            patch("task_coordinator.work_adapter.git", return_value=b"deadbeef\trefs/heads/main") as remote,
        ):
            result = approve(self.journal, 1, self.policy, token)
            self.assertEqual(result.detail, "Default branch moved; patch retained")
            remote.assert_called_once()
        return token

    def test_moved_base_reports_need_for_fresh_validation(self):
        self.moved_attempt()
        page = render_work(self.journal.history())
        self.assertIn("Default branch moved", page)
        self.assertIn("work-refresh", page)
        self.assertNotIn("<strong>Awaiting human approval", page)

    def advance(self, conflict=False):
        """Create a newer upstream commit without changing the retained index."""
        remote = self.root / "upstream"
        subprocess.run(["git", "clone", "-q", str(self.repo), str(remote)], check=True)
        if conflict:
            (remote / "docs").mkdir()
            (remote / "docs/plan.md").write_text("unrelated upstream plan")
        else:
            (remote / "upstream.txt").write_text("new base")
        subprocess.run(["git", "add", "."], cwd=remote, check=True)
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com",
                        "commit", "-qm", "advance"], cwd=remote, check=True)
        self.git("fetch", "-q", str(remote), "main")
        return self.git("rev-parse", "FETCH_HEAD")

    def refresh(self, tip, *, after=None):
        with (
            patch("task_coordinator.work_review.live_tip", side_effect=[tip, after or tip]),
            patch("task_coordinator.work_review.fetch_tip"),
            patch("task_coordinator.work_adapter.run_claude") as agent,
            patch("task_coordinator.work_review.publish_draft") as publish,
        ):
            try:
                return validate(self.journal, 1, self.policy, Path(sys.executable), ["test_links.py"], refresh=True)
            finally:
                agent.assert_not_called()
                publish.assert_not_called()

    def test_refresh_requires_new_approval_and_publishes_verified_parent_only(self):
        old = self.moved_attempt()
        tip = self.advance()
        original = self.artifact.read_bytes()
        tree = self.git("write-tree")
        evidence = self.refresh(tip)
        self.assertEqual(evidence["counts"], [1, 1])
        self.assertEqual(evidence["binding"]["base_sha"], tip)
        self.assertEqual(evidence["original"]["base_sha"], self.base)
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)
        self.assertEqual(self.git("write-tree"), tree)
        self.assertEqual(self.artifact.read_bytes(), original)
        self.assertNotEqual(Path(evidence["artifact"]), self.artifact)
        self.assertNotEqual(old, evidence["validation"])
        with self.assertRaisesRegex(WorkError, "latest"):
            approve(self.journal, 1, self.policy, old)
        self.assertEqual(self.journal.history()[0]["state"], "blocked")
        self.assertIn(tip[:10], render_work(self.journal.history()))
        with (
            patch("task_coordinator.work_review.gh", return_value=b"main"),
            patch("task_coordinator.work_review.git_identity",
                  return_value=["-c", "user.name=Test", "-c", "user.email=test@example.com"]),
            patch("task_coordinator.work_adapter.fetch_issue", return_value=self.issue),
            patch("task_coordinator.work_adapter.git", side_effect=[f"{tip}\trefs/heads/main".encode(), b""]) as git,
            patch("task_coordinator.work_adapter.gh", return_value=b"https://github.com/owner/demo/pull/14") as gh,
        ):
            result = approve(self.journal, 1, self.policy, evidence["validation"])
        args = gh.call_args.args[0]
        body = args[args.index("--body") + 1]
        self.assertIn(tip[:10], body)
        self.assertNotIn(self.base[:10], body)
        self.assertNotIn("upstream.txt", body)
        self.assertIn("1 passed on the candidate", body)
        self.assertEqual(result.state, "draft_pr")
        commit = git.call_args.args[0][-1].split(":")[0]
        self.assertEqual(self.git("rev-parse", commit + "^"), tip)
        self.assertEqual(self.git("show", commit + ":docs/plan.md"), "plan")
        self.assertEqual(self.git("show", commit + ":upstream.txt"), "new base")

    def test_refresh_conflict_preserves_original_and_blocks(self):
        self.moved_attempt()
        original = self.artifact.read_bytes()
        tip = self.advance(conflict=True)
        with (patch("task_coordinator.work_review.run_suite") as suite,
              self.assertRaisesRegex(WorkError, "reapply")):
            self.refresh(tip)
        suite.assert_not_called()
        self.assertEqual(original, self.artifact.read_bytes())
        self.assertIn("Validation failed · reapply", render_work(self.journal.history()))

    def test_refresh_detects_second_move_and_tampered_candidate(self):
        self.moved_attempt()
        tip = self.advance()
        with patch("task_coordinator.work_review.run_suite", return_value=Counter({"test": 1})):
            with self.assertRaisesRegex(WorkError, "live recheck"):
                self.refresh(tip, after="b" * 40)
            evidence = self.refresh(tip)
        Path(evidence["artifact"]).write_text("tampered")
        with (patch("task_coordinator.work_review.gh") as gh, self.assertRaisesRegex(WorkError, "patch changed")):
            approve(self.journal, 1, self.policy, evidence["validation"])
        gh.assert_not_called()

    def test_refresh_requires_original_tests_and_authorized_issue(self):
        self.moved_attempt()
        with self.assertRaisesRegex(WorkError, "scope"):
            validate(self.journal, 1, self.policy, Path(sys.executable), ["other.py"], refresh=True)
        with (patch("task_coordinator.work_review.fetch_issue", return_value={**self.issue, "labels": []}),
              patch("task_coordinator.work_review.fetch_tip") as fetch,
              self.assertRaisesRegex(WorkError, "live inputs")):
            validate(self.journal, 1, self.policy, Path(sys.executable), ["test_links.py"], refresh=True)
        fetch.assert_not_called()

    def test_refresh_after_direct_publish_block_without_bash_denial(self):
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-qm", "local candidate")
        path = self.root / "intent.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), "commit_sha": self.git("rev-parse", "HEAD")}))
        (self.root / "agent.log").write_text(json.dumps({"type": "result", "is_error": False, "subtype": "success"}))
        with self.journal.connect() as db:
            db.execute("UPDATE work_attempts SET detail='Default branch moved; patch retained'")
        tip = self.git("-c", "user.name=Test", "-c", "user.email=test@example.com",
                       "commit-tree", self.base + "^{tree}", "-p", self.base, "-m", "new main")
        with patch("task_coordinator.work_review.run_suite", return_value=Counter({"test": 1})):
            evidence = self.refresh(tip)
        self.assertEqual(evidence["binding"]["base_sha"], tip)
        self.assertNotIn("Bash permission denied", render_work(self.journal.history()))

    def test_refresh_rejects_rewritten_history_and_unchanged_base(self):
        self.moved_attempt()
        unrelated = self.git("-c", "user.name=Test", "-c", "user.email=test@example.com",
                             "commit-tree", self.base + "^{tree}", "-m", "unrelated root")
        for tip in (unrelated, self.base):
            with self.assertRaisesRegex(WorkError, "reapply"):
                self.refresh(tip)

    def test_refresh_rejects_failed_candidate_and_unknown_attempt(self):
        token = self.moved_attempt()
        tip = self.advance()
        with (patch("task_coordinator.work_review.run_suite", side_effect=[Counter({"test": 1}), WorkError("failure")]),
              self.assertRaisesRegex(WorkError, "candidate")):
            self.refresh(tip)
        with self.assertRaisesRegex(WorkError, "latest"):
            approve(self.journal, 1, self.policy, token)
        with self.journal.connect() as db:
            db.execute("UPDATE work_attempts SET state='unknown'")
        with self.assertRaisesRegex(WorkError, "Only a publication"):
            self.refresh(tip)

    def check_local(self):
        intent = self.root / "intent.json"
        intent.write_text(json.dumps(dict(json.loads(intent.read_text()), publish=False)))
        with self.journal.connect() as db:
            db.execute("UPDATE work_attempts SET state='prepared'")
        self.policy = replace(self.policy, targets=(replace(self.target, verified_label="verified"),))
        result = validate(self.journal, 1, self.policy, Path(sys.executable), ["test_links.py"], local=True)
        self.assertEqual(result["counts"], [1, 1])
        self.assertIn("Local patch independently checked", render_work(self.journal.history()))
        return result["validation"]

    def test_checked_local_patch_allows_only_exact_label(self):
        from task_coordinator.work_recovery import transition

        token = self.check_local()
        with self.assertRaises(WorkError):
            approve(self.journal, 1, self.policy, token)
        with (self.journal.session(), patch("task_coordinator.work_recovery.command") as post,
              patch("task_coordinator.work_recovery.gh", return_value=b'{"name":"verified"}'),
              patch("task_coordinator.work_recovery.live_tip", return_value="moved") as tip,
              patch("task_coordinator.work_recovery.fetch_issue", return_value=self.issue) as read):
            for key, label in ((token, "other"), ("stale", "verified"), (token, "verified")):
                with self.assertRaises(WorkError):
                    transition(self.journal, self.policy, 1, key, label)
            post.assert_not_called()
            tip.return_value = self.base
            read.side_effect = [self.issue, dict(self.issue, labels=[*self.issue["labels"], {"name": "verified"}])]
            transition(self.journal, self.policy, 1, token, "verified")
            with self.assertRaises(WorkError):
                transition(self.journal, self.policy, 1, token, "verified")
            post.assert_called_once()
            self.assertIn("repos/owner/demo/issues/13/labels", post.call_args.args[0])
            self.assertEqual(json.loads(post.call_args.kwargs["input_data"]), {"labels": ["verified"]})
            self.assertEqual(self.journal.history()[0]["state"], "labelled")

    def test_unknown_label_outcome_reconciles_without_writing_again(self):
        from task_coordinator.work_recovery import reconcile, transition

        token = self.check_local()
        with (self.journal.session(), patch("task_coordinator.work_recovery.command", side_effect=OSError) as post,
              patch("task_coordinator.work_recovery.gh", return_value=b'{"name":"verified"}'),
              patch("task_coordinator.work_recovery.live_tip", return_value=self.base),
              patch("task_coordinator.work_recovery.fetch_issue", return_value=self.issue) as read):
            with self.assertRaisesRegex(WorkError, "uncertain"):
                transition(self.journal, self.policy, 1, token, "verified")
            self.assertEqual(self.journal.history()[0]["state"], "unknown")
            with self.assertRaises(WorkError):
                transition(self.journal, self.policy, 1, token, "verified")
            with self.assertRaises(WorkError):
                reconcile(self.journal, self.policy, 1, "absent")
            read.return_value = dict(self.issue, labels=[{"name": "verified"}])
            with self.assertRaises(WorkError):
                reconcile(self.journal, self.policy, 1, "label")
            read.return_value = dict(self.issue, labels=[*self.issue["labels"], {"name": "verified"}])
            self.assertEqual(reconcile(self.journal, self.policy, 1, "label"), "labelled")
            post.assert_called_once()
