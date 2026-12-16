"""Model selection and isolation contracts; no live Claude or Ollama requests."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from task_coordinator.agent_backend import (
    OLLAMA_URL,
    AgentBackend,
    check_version,
    claude_command,
    claude_env,
    claude_settings,
    verify_ollama,
)
from task_coordinator.work_adapter import WorkError, host_env, preflight, run_claude


class AgentBackendTests(unittest.TestCase):
    def test_default_claude_uses_login_not_inherited_tokens_or_endpoint(self):
        with patch.dict(os.environ, {"GITHUB_TOKEN": "secret", "GH_TOKEN": "secret",
                                     "ANTHROPIC_API_KEY": "secret", "ANTHROPIC_BASE_URL": "https://example.test"}):
            env = claude_env(AgentBackend(), host_env())
        self.assertNotIn("GH_TOKEN", env)
        self.assertNotIn("GITHUB_TOKEN", env)
        self.assertNotIn("ANTHROPIC_API_KEY", env)
        self.assertNotIn("ANTHROPIC_BASE_URL", env)

    def test_ollama_exact_local_model_no_fallback_and_single_worker(self):
        backend = AgentBackend("ollama", "qwen3-coder:30b")
        env = claude_env(backend, {})
        self.assertEqual(env["ANTHROPIC_BASE_URL"], OLLAMA_URL)
        self.assertEqual(env["ANTHROPIC_AUTH_TOKEN"], "ollama")
        self.assertEqual(env["ANTHROPIC_API_KEY"], "")
        for key in ("ANTHROPIC_MODEL", "ANTHROPIC_DEFAULT_HAIKU_MODEL", "ANTHROPIC_DEFAULT_SONNET_MODEL",
                    "ANTHROPIC_DEFAULT_OPUS_MODEL", "ANTHROPIC_SMALL_FAST_MODEL"):
            self.assertEqual(env[key], backend.model)
        self.assertEqual(backend.max_parallel, 1)
        args = claude_command(backend, Path("/tmp/workspace"))
        self.assertEqual(args[0], "claude")
        self.assertEqual(args[args.index("--model") + 1], backend.model)
        self.assertNotIn("codex", args)
        self.assertNotIn("--dangerously-skip-permissions", args)
        self.assertEqual(AgentBackend("ollama", "qwen3").model, "qwen3:latest")
        for model in (None, "qwen3:cloud", "qwen-cloud:latest", "https://remote/test", "-unexpected"):
            with self.assertRaises(ValueError):
                AgentBackend("ollama", model)

    def test_settings_deny_external_tools_and_unsandboxed_commands(self):
        settings = claude_settings(Path("/tmp/workspace"))
        self.assertTrue(settings["disableAllHooks"])
        self.assertTrue(settings["permissions"]["blockReadsOutsideWorkingDirectories"])
        self.assertTrue(settings["permissions"]["blockWritesOutsideWorkingDirectories"])
        self.assertIn("mcp__*", settings["permissions"]["deny"])
        self.assertNotIn("Bash", settings["permissions"]["allow"])
        sandbox = settings["sandbox"]
        self.assertTrue(sandbox["enabled"])
        self.assertTrue(sandbox["failIfUnavailable"])
        self.assertFalse(sandbox["allowUnsandboxedCommands"])
        self.assertEqual(sandbox["network"]["allowedDomains"], [])
        self.assertTrue(sandbox["network"]["strictAllowlist"])

    def test_local_preflight_rejects_missing_cloud_or_nontool_model(self):
        backend = AgentBackend("ollama", "qwen3:8b")
        local = {"name": backend.model, "size": 5_000_000_000}
        with patch("task_coordinator.agent_backend.ollama_json",
                   side_effect=[{"models": [local]}, {"capabilities": ["completion", "tools"]}]) as req:
            verify_ollama(backend)
            self.assertEqual(req.call_args_list[1].args, ("/api/show", {"model": backend.model}))
        cases = [
            [{"models": []}],
            [{"models": [{**local, "remote_host": "https://ollama.com"}]}],
            [{"models": [local]}, {"remote_model": "qwen-cloud", "capabilities": ["tools"]}],
            [{"models": [local]}, {"capabilities": ["completion"]}],
        ]
        for responses in cases:
            with (
                patch("task_coordinator.agent_backend.ollama_json", side_effect=responses),
                self.assertRaises(ValueError),
            ):
                verify_ollama(backend)

    def test_ollama_does_not_need_or_check_claude_subscription(self):
        command_help = " ".join(claude_command(AgentBackend(), Path("/tmp/workspace")))
        backend = AgentBackend("ollama", "qwen3:8b")
        with (
            patch("task_coordinator.work_adapter.shutil.which", return_value="/bin/fake"),
            patch("task_coordinator.work_adapter.gh", return_value=b"fake-token"),
            patch(
                "task_coordinator.work_adapter.command",
                side_effect=[b"2.1.345 (Claude Code)", command_help.encode()],
            ) as command,
            patch("task_coordinator.work_adapter.verify_ollama") as verify,
        ):
            preflight(Path("/tmp"), True, False, backend)
        verify.assert_called_once_with(backend)
        self.assertEqual(command.call_count, 2)
        self.assertTrue(all(call.args[0][0] == "claude" for call in command.call_args_list))
        with self.assertRaises(ValueError):
            check_version("2.1.1 (Claude Code)")

    def test_agent_rejects_incomplete_results_and_unexpected_denials(self):
        results = [
            ({"type": "result", "subtype": "success", "is_error": False, "permission_denials": []}, True),
            ({"type": "result", "subtype": "error_max_turns", "is_error": True}, False),
            ({"type": "result", "subtype": "success", "is_error": False, "permission_denials": [{"tool": "Bash"}]},
             False),
            ({"type": "result", "subtype": "success", "is_error": False,
              "permission_denials": [{"tool_name": "Bash"}, {"tool_name": "Write"}]}, False),
            ({"type": "result", "subtype": "error_max_turns", "is_error": True,
              "permission_denials": [{"tool_name": "Bash"}]}, False),
            ({"type": "assistant"}, False),
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            workspace = root / "workspace"
            workspace.mkdir()
            for i, (event, success) in enumerate(results):
                def fake_command(*_args, event=event, **kwargs):
                    kwargs["output"].write((json.dumps(event) + "\n").encode())
                    return b""

                trace = root / f"{i}.log"
                with patch("task_coordinator.work_adapter.command", side_effect=fake_command):
                    if success:
                        run_claude(workspace, "prompt", trace, 60, AgentBackend())
                    else:
                        with self.assertRaises(WorkError):
                            run_claude(workspace, "prompt", trace, 60, AgentBackend())

    def test_bash_denial_requires_review_only_after_one_successful_result(self):
        success = {"type": "result", "subtype": "success", "is_error": False}
        denial = {"tool_name": "Bash", "tool_input": {"command": "python linkcheck.py"}}
        recovered = {**success, "permission_denials": [denial]}
        cases = [
            ([success], False),
            ([{"type": "assistant"}, recovered], True),
            ([{**success, "permission_denials": [denial, denial]}], True),
            ([recovered, success], None),
            ([{**success, "permission_denials": None}], None),
            ([{**recovered, "is_error": True}], None),
        ]
        for events, expected in cases:
            with self.subTest(events=events), tempfile.TemporaryDirectory() as directory:
                workspace = Path(directory)
                trace = workspace / "agent.log"

                def fake_command(*args, events=events, **kwargs):
                    for event in events:
                        kwargs["output"].write((json.dumps(event) + "\n").encode())

                with patch("task_coordinator.work_adapter.command", side_effect=fake_command):
                    if expected is None:
                        with self.assertRaises(WorkError):
                            run_claude(workspace, "prompt", trace, 60, AgentBackend())
                    else:
                        self.assertIs(run_claude(workspace, "prompt", trace, 60, AgentBackend()), expected)
