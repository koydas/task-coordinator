"""Offline PR metadata regressions, including the repo-orchestrator #29 publication."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from task_coordinator.pull_request import draft_text
from task_coordinator.work_adapter import input_digest, publish_draft
from task_coordinator.work_policy import Target


class DraftTests(unittest.TestCase):
    def setUp(self):
        self.issue = {"number": 13, "title": "M4 design: specify the first read-only remediation plan for D2",
                      "body": "Private issue details", "labels": [{"name": "ai-ready"}], "state": "open"}

    def render(self, files, *, counts=None, delta=b"A\0docs/m4/plan.md\0M\0docs/workflows.md\0"):
        contents = {str(i): body for i, body in enumerate(files.values())}

        def read(args):
            if args[0] == "diff":
                return delta
            if args[0] == "ls-tree":
                self.assertEqual(args[-1], "base")
                return b"".join(f"100644 blob {i} 42\t{name}\0".encode() for i, name in enumerate(files))
            self.assertEqual(args[:2], ["cat-file", "blob"])
            return contents[args[2]].encode()
        return draft_text(read, self.issue, "base", "candidate", counts)

    def test_issue_13_has_useful_title_changes_and_independent_results(self):
        title, body = self.render({}, counts=(155, 157))
        self.assertEqual(title, "docs(m4): specify the first read-only remediation plan for D2 (#13)")
        for phrase in ("Refs #13", "Add `docs/m4/plan.md`", "Update `docs/workflows.md`",
                       "155 passed on the base", "157 passed on the candidate", "Human review required"):
            self.assertIn(phrase, body)
        self.assertNotIn(self.issue["body"], body)

    def test_custom_template_and_title_override_guide_without_claiming_ci(self):
        for root in (".github/", "docs/", ""):
            with self.subTest(root=root):
                title, body = self.render({
                    root + "PULL_REQUEST_TEMPLATE.md":
                        '---\ntitle: "[#{{issue_number}}] {{subject}}"\n---\n## 🎯 Goal\n'
                        '## 📦 Changes\n## 🧪 Validation\n- [ ] All CI checks pass\n## Risks\nReview migration.',
                    "CONTRIBUTING.md": "PR title: `fallback <subject>`\n## PR body\n```md\nNot selected\n```",
                })
                self.assertEqual(title, "[#13] specify the first read-only remediation plan for D2")
                self.assertNotIn("Not selected", body)
                self.assertIn("## 🎯 Goal\n\nM4 design", body)
                self.assertIn("## 📦 Changes\n\n- Add", body)
                self.assertIn("## 🧪 Validation\n\nNo independent test results", body)
                self.assertIn("- [ ] All CI checks pass", body)
                self.assertIn("Review migration.", body)
                self.assertNotIn("## Tests", body)

    def test_contribution_guide_supplies_missing_fields(self):
        guide = ("## PR title\n\n```\n[<scope>] <subject>\n```\n## PR description template\n"
                 "```markdown\n## What\n## How\n## Testing\nRefs #<issue-number>\n```")
        title, body = self.render({"docs/CONTRIBUTING.md": guide}, counts=(1, 2))
        self.assertTrue(title.startswith("[m4] specify"))
        self.assertEqual(body.count("Refs #13"), 1)
        self.assertIn("## Testing\n\nIndependent pytest", body)
        title, body = self.render({"CONTRIBUTING.md": guide, ".github/pull_request_template.md": "Local checklist"})
        self.assertTrue(title.startswith("[m4] specify"))
        self.assertIn("Local checklist", body)
        self.assertNotIn("## What", body)

    def test_named_templates_and_ambiguous_selection(self):
        files = {".github/PULL_REQUEST_TEMPLATE/bug.md": "Bug form",
                 ".github/PULL_REQUEST_TEMPLATE/feature.md": "Feature form"}
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            self.render(files)
        self.issue["labels"].append({"name": "Bug"})
        self.assertIn("Bug form", self.render(files)[1])
        files[".github/PULL_REQUEST_TEMPLATE/docs.md"] = "Doc form"
        self.assertIn("Doc form", self.render(files)[1])

    def test_conventional_subject_and_explicit_body_tokens(self):
        self.issue["title"] = "fix(api): restore response (#13)"
        title, body = self.render({"pull_request_template.txt": "{{summary}}\n{{changes}}\n{{tests}}"},
                                  delta=b"D\0src/removed.py\0")
        self.assertEqual(title, self.issue["title"])
        self.assertEqual(body.count("Remove `src/removed.py`"), 1)
        self.assertEqual(body.count("No independent"), 1)
        self.assertNotIn("{{", body)

    def test_no_nested_replacements_and_no_unverified_counts(self):
        self.issue["title"] = "Fix {{tests}}\n## @team"
        title, body = self.render({"pull_request_template.md": "## Summary\n{{summary}}"})
        self.assertNotIn("\n", title)
        self.assertNotIn("@team", body)
        self.assertEqual(body.count("No independent test results"), 1)
        for counts in ((2, 0), (12, 11), (True, 5)):
            with self.assertRaises(ValueError):
                self.render({}, counts=counts)

    def test_pinned_base_ignores_candidate_templates_and_worktree_edits(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)

            def read(args):
                return subprocess.check_output(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com",
                                                *args], cwd=repo)

            read(["init", "-q"])
            template = repo / "docs/PULL_REQUEST_TEMPLATE.md"
            template.parent.mkdir()
            for text in ("Base checklist", "Candidate override"):
                template.write_text(text)
                read(["add", "."])
                read(["commit", "-qm", text])
            template.write_text("Uncommitted override")
            _, body = draft_text(read, self.issue, "HEAD^", "HEAD")
            self.assertIn("Base checklist", body)
            self.assertNotIn("override", body)

    def test_invalid_template_stops_before_push(self):
        with (
            patch("task_coordinator.work_adapter.fetch_issue", return_value=self.issue),
            patch("task_coordinator.work_adapter.git", return_value=b"abc\trefs/heads/main") as git,
            patch("task_coordinator.work_adapter.command", side_effect=[
                b"M\0docs/plan.md\0", b"120000 blob abc 10\t.github/pull_request_template.md\0"]),
            patch("task_coordinator.work_adapter.gh") as gh,
        ):
            result = publish_draft(Path("."), Target("owner/demo", ("docs/",)), 13, "main", "abc",
                                   input_digest(self.issue), "ai-ready")
        self.assertEqual(result.state, "blocked")
        git.assert_called_once()
        gh.assert_not_called()

    def test_repository_goal_and_checklist_styles(self):
        title, body = self.render({".github/pull_request_template.md":
                                   "<!-- PR title: [{{scope}}] {{subject}} -->\n"
                                   "## 🎯 Goal\nClearly describe what this PR delivers.\n"
                                   "## 📦 Changes\n- ...\n## 🧪 Validation\n- [ ] Tests pass\n"
                                   "## ⚠️ Risks\nDescribe risks.\n## 🔁 Checklist\n- [ ] Clean code"})
        self.assertEqual(title, "[m4] specify the first read-only remediation plan for D2")
        self.assertNotIn("Clearly describe", body)
        self.assertNotIn("- ...", body)
        self.assertIn("Describe risks.", body)
        self.assertEqual(body.count("- [ ]"), 2)
        _, body = self.render({".github/pull_request_template.md": "- [ ] All CI checks pass"}, counts=(155, 157))
        self.assertIn("- [ ] All CI checks pass", body)
        self.assertIn("157 passed on the candidate", body)
        self.assertNotIn("[x]", body)

    def test_original_issue_and_verified_results_stay_out_of_unrelated_fields(self):
        self.issue["title"] = "Handle missing reports"
        self.issue["labels"].append({"name": "bug"})
        title, body = self.render({"AGENTS.md": "PR title: `<type>(<scope>): <subject>`"},
                                  delta=b"M\0src/report.py\0")
        self.assertEqual(title, "fix: Handle missing reports")
        self.assertIn("Refs #13", body)
        self.assertNotIn("passed on", body)
        self.assertIn("No independent", body)
