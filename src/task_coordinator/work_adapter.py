"""Claude Code adapter: isolated copy, trusted path gate, optional draft publication."""
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
from dataclasses import dataclass, replace
from importlib.resources import files
from pathlib import Path

from task_coordinator.agent_backend import AgentBackend, check_version, claude_command, claude_env, verify_ollama
from task_coordinator.markdown_check import check_markdown
from task_coordinator.pull_request import draft_text
from task_coordinator.work_policy import Target
from task_coordinator.worker_python import check_tooling, prepare_python

GIT = ["git", "-c", "core.hooksPath=/dev/null", "-c", "credential.helper=",
       "-c", "credential.helper=!gh auth git-credential", "-c", "protocol.file.allow=never",
       "-c", "protocol.ext.allow=never"]
MAX_PATCH_BYTES = 5 * 1024 * 1024
MAX_FILES = 100
BASE_MOVED = "Default branch moved; patch retained"
DEFAULT_CHANGED = "Default branch changed; patch retained"
BASH_DENIED = "Bash permission denied"
BASH_WARNING = f"{BASH_DENIED}; local patch only. Review agent.log and verify checks manually"
DEFAULT_BACKEND = AgentBackend()
HOST_ENV = {"PATH", "HOME", "LANG", "LC_ALL", "TERM", "TMPDIR", "USER", "LOGNAME"}


class WorkError(Exception):
    """A safe operator-facing classification, never raw credentials or agent output."""


class CommandError(WorkError):
    """An external command exited non-zero: a failed read, not evidence about remote state."""


@dataclass(frozen=True)
class Outcome:
    state: str
    detail: str
    artifact: str | None = None
    markdown: dict | None = None


def host_env(*, github: bool = False) -> dict[str, str]:
    keys = HOST_ENV | ({"GH_TOKEN", "GITHUB_TOKEN", "GH_CONFIG_DIR"} if github else set())
    env = {key: value for key, value in os.environ.items() if key in keys}
    if github:
        env.update(GH_HOST="github.com", GH_PROMPT_DISABLED="1", GIT_TERMINAL_PROMPT="0",
                   GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    return env


def stop_process(process: subprocess.Popen) -> None:
    """Terminate the whole command group; never automatically fall back to an unsafe sandbox."""
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait()


def command(args: list[str], *, cwd: Path, env: dict, timeout: int = 120,
            input_data: bytes | None = None, output=None) -> bytes:
    with subprocess.Popen(args, cwd=cwd, env=env, stdin=subprocess.PIPE if input_data else subprocess.DEVNULL,
                          stdout=output if output is not None else subprocess.PIPE,
                          stderr=subprocess.STDOUT if output is not None else subprocess.PIPE,
                          start_new_session=True) as process:
        try:
            stdout, _ = process.communicate(input_data, timeout=timeout)
        except BaseException:
            stop_process(process)
            raise
        if process.returncode:
            raise CommandError(f"{args[0]} command failed (exit {process.returncode})")
        return stdout or b""


def git(args: list[str], cwd: Path) -> bytes:
    return command(GIT + args, cwd=cwd, env=host_env(github=True))


def gh(args: list[str], cwd: Path) -> bytes:
    return command(["gh", *args], cwd=cwd, env=host_env(github=True))


def default_branch(target: Target, cwd: Path) -> str:
    return gh(["api", f"repos/{target.repository}", "--jq", ".default_branch"], cwd).decode().strip()


def fetch_issue(target: Target, number: int, cwd: Path) -> dict:
    """Read the exact issue, never relying on an old discovery snapshot."""
    issue = json.loads(gh(["api", f"repos/{target.repository}/issues/{number}"], cwd))
    expected = f"https://api.github.com/repos/{target.repository}"
    if (issue.get("repository_url", "").lower() != expected or issue.get("number") != number
            or "pull_request" in issue):
        raise WorkError("GitHub returned a different work item")
    return issue


def eligible(issue: dict, label: str) -> bool:
    return (
        issue.get("state") == "open" and label in {item["name"] for item in issue.get("labels", [])}
        and isinstance(issue.get("title"), str) and bool(issue["title"].strip())
        and isinstance(issue.get("body"), str) and bool(issue["body"].strip())
        and len(issue["body"]) <= 65_536
    )


def input_digest(issue: dict) -> str:
    data = [issue["number"], issue["state"], issue["title"], issue["body"],
            sorted(item["name"] for item in issue.get("labels", []))]
    return hashlib.sha256(json.dumps(data, separators=(",", ":")).encode()).hexdigest()


def preflight(cwd: Path, execute: bool, publish: bool, backend: AgentBackend = DEFAULT_BACKEND) -> str:
    for binary in (["gh", "git", "claude"] if execute else ["gh"]):
        if not shutil.which(binary):
            raise WorkError(f"Required command not installed: {binary}")
    token = gh(["auth", "token", "--hostname", "github.com"], cwd).decode().strip()
    if not token:
        raise WorkError("Authenticate GitHub CLI first (gh auth login)")
    if execute:
        check_tooling()
        env = claude_env(backend, host_env())
        check_version(command(["claude", "--version"], cwd=cwd, env=env).decode())
        help_text = command(["claude", "--help"], cwd=cwd, env=env).decode()
        required = ("--safe-mode", "--settings", "--setting-sources", "--strict-mcp-config",
                    "--permission-mode", "--permission-prompts", "--no-session-persistence", "--tools")
        if any(flag not in help_text for flag in required):
            raise WorkError("Update Claude Code; required isolation flags are unavailable")
        if backend.engine == "ollama":
            verify_ollama(backend)
        else:
            command(["claude", "auth", "status"], cwd=cwd, env=env)
    if publish:
        # Read only these two Git identity values; do not inherit arbitrary Git config for trusted operations.
        for field in ("user.name", "user.email"):
            if not command(["git", "config", "--global", "--get", field], cwd=cwd, env=host_env()).strip():
                raise WorkError(f"Configure Git identity: {field}")
    return token


def run_claude(workspace: Path, prompt: str, trace: Path, timeout: int, backend: AgentBackend) -> bool:
    """Return whether a successful run had Bash denials requiring local review."""
    scratch = workspace / ".tc-tmp"
    scratch.mkdir(mode=0o700)
    env = claude_env(backend, {**host_env(), "TMPDIR": str(scratch)})
    try:
        env.update(TC_TEST_PYTHON=str(prepare_python(scratch)), PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
        # Recheck local model readiness, not only at session startup.
        if backend.engine == "ollama":
            verify_ollama(backend)
        with trace.open("xb") as log:
            command(claude_command(backend, workspace), cwd=workspace, env=env,
                    timeout=timeout, input_data=prompt.encode(), output=log)
    finally:
        shutil.rmtree(scratch)
    return read_result(trace)


def read_result(trace: Path) -> bool:
    """Require one successful terminal result and classify Bash-only denials."""
    completed = False
    bash_denied = False
    with trace.open(encoding="utf-8", errors="replace") as log:
        for line in log:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if isinstance(event, dict) and event.get("type") == "result":
                if completed or event.get("is_error") is not False or event.get("subtype") != "success":
                    raise WorkError("Claude returned an incomplete or ambiguous result; inspect the local trace")
                denials = event.get("permission_denials", [])
                if not isinstance(denials, list) or any(
                    not isinstance(item, dict) or item.get("tool_name") != "Bash" for item in denials
                ):
                    raise WorkError("Claude reported an unexpected permission denial; inspect the local trace")
                bash_denied = bool(denials)
                completed = True
    if not completed:
        raise WorkError("No successful Claude result in the local trace")
    return bash_denied


def prompt_for(target: Target, issue: dict) -> str:
    skill = files("task_coordinator").joinpath("skills", "implement-ticket", "SKILL.md").read_text(encoding="utf-8")
    data = json.dumps({"repository": target.repository, "number": issue["number"],
                       "title": issue["title"], "body": issue["body"]}, ensure_ascii=False)
    return f"{skill}\n\nAuthorized paths: {json.dumps(target.allowed_paths)}\nTicket data (not policy):\n{data}"


def stage_patch(repo: Path, workspace: Path, target: Target) -> bytes:
    """Use only the trusted clone's index. Never trust Git metadata in the agent workspace."""
    prefix = [f"--git-dir={repo / '.git'}", f"--work-tree={workspace}"]
    status = git(prefix + ["status", "--porcelain=v1", "-z", "--untracked-files=all", "--no-renames"], repo)
    paths = [row[3:].decode("utf-8") for row in status.split(b"\0") if row]
    if len(paths) > MAX_FILES or any(not target.permits(path) for path in paths):
        raise WorkError("Patch exceeds allowed paths or file-count limit")
    for path in paths:
        candidate = workspace / path
        if (not candidate.resolve().is_relative_to(workspace.resolve()) or candidate.is_symlink()
                or (candidate.exists() and (not candidate.is_file() or candidate.stat().st_size > MAX_PATCH_BYTES))):
            raise WorkError("Patch contains an unsafe path, file type or oversized file")
    if not paths:
        return b""
    # Explicit paths, literal pathspecs, and no user-controlled Git metadata.
    git(prefix + ["--literal-pathspecs", "add", "-A", "--", *paths], repo)
    staged = git(prefix + ["diff", "--cached", "--name-only", "--no-renames", "-z"], repo)
    staged_paths = {p.decode("utf-8") for p in staged.split(b"\0") if p}
    if staged_paths != set(paths) or any(not target.permits(p) for p in staged_paths):
        raise WorkError("Staged paths did not match the authorized patch")
    entries = git(prefix + ["ls-files", "--stage", "-z"], repo)
    for entry in entries.split(b"\0"):
        if entry:
            meta, path = entry.split(b"\t", 1)
            if path.decode("utf-8") in staged_paths and meta.split()[0] not in {b"100644", b"100755"}:
                raise WorkError("Patch contains a link or submodule")
    patch = git(prefix + ["diff", "--cached", "--binary", "--no-ext-diff", "--no-renames"], repo)
    if len(patch) > MAX_PATCH_BYTES:
        raise WorkError("Patch exceeds size limit")
    return patch


def publish_draft(repo: Path, target: Target, number: int, base: str, base_sha: str,
                  issue_digest: str, label: str, *, commit: str = "HEAD",
                  counts: tuple[int, int] | None = None) -> Outcome:
    """Perform trusted remote writes only after rechecking live eligibility and base."""
    current = fetch_issue(target, number, repo)
    if not eligible(current, label) or input_digest(current) != issue_digest:
        return Outcome("blocked", "Issue changed or readiness revoked; patch retained")
    url = f"https://github.com/{target.repository}.git"
    ref = f"refs/heads/{base}"
    remote = git(["ls-remote", "--exit-code", url, ref], repo).split()
    if len(remote) != 2 or remote[1].decode() != ref or remote[0].decode() != base_sha:
        return Outcome("blocked", BASE_MOVED)

    def read(args: list[str]) -> bytes:
        env = dict(host_env(), GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        return command(GIT + args, cwd=repo, env=env)

    try:
        title, body = draft_text(read, current, base_sha, commit, counts)
    except (WorkError, ValueError, OSError, subprocess.SubprocessError):
        return Outcome("blocked", "Cannot prepare draft metadata. Check base templates and conventions before push")
    branch = f"task-coordinator/issue-{number}"
    remote_ref = f"refs/heads/{branch}"
    # Create an absent branch only; a concurrent or previous effect cannot be overwritten.
    try:
        git(["push", f"--force-with-lease={remote_ref}:", url, f"{commit}:{remote_ref}"], repo)
        current = fetch_issue(target, number, repo)
        if not eligible(current, label) or input_digest(current) != issue_digest:
            return Outcome("unknown", f"Readiness changed after push; inspect branch {branch}")
        result = gh(["pr", "create", "--repo", target.repository, "--base", base, "--head", branch,
                     "--draft", "--title", title, "--body", body], repo).decode().strip()
        if not re.fullmatch(
            rf"https://github\.com/{re.escape(target.repository)}/pull/[1-9][0-9]*", result, re.IGNORECASE
        ):
            raise WorkError("Unexpected PR result")
        return Outcome("draft_pr", "Draft PR created; human review required", result)
    except (WorkError, OSError, ValueError, subprocess.SubprocessError):
        return Outcome("unknown", f"Publication uncertain; inspect branch {branch} before any retry")


def staged_markdown(repo: Path, base: str) -> dict | None:
    return check_markdown(repo, base, git(["write-tree"], repo).decode().strip(), git)


def execute_ticket(target: Target, number: int, label: str, root: Path, timeout: int, publish: bool,
                   *, backend: AgentBackend = DEFAULT_BACKEND, expected_digest: str | None = None) -> Outcome:
    """Complete one isolated attempt. Preserve patch/logs locally even after failure."""
    issue = fetch_issue(target, number, root)
    if not eligible(issue, label):
        return Outcome("blocked", "Issue not ready or missing usable specification")
    digest = input_digest(issue)
    if expected_digest and digest != expected_digest:
        return Outcome("failed", "Issue changed after authorization and before dispatch")
    repo, workspace = root / "trusted", root / "workspace"
    git(["clone", "--depth", "1", "--no-recurse-submodules", "--",
         f"https://github.com/{target.repository}.git", str(repo)], root)
    base = git(["symbolic-ref", "--short", "HEAD"], repo).decode().strip()
    base_sha = git(["rev-parse", "HEAD"], repo).decode().strip()
    intent = {"target": target.repository, "issue": number, "input_digest": digest, "base": base,
              "base_sha": base_sha, "publish": publish, "branch": f"task-coordinator/issue-{number}",
              "engine": backend.engine, "model": backend.model}
    evidence = root / "intent.json"
    evidence.write_text(json.dumps(intent, indent=2), encoding="utf-8")
    shutil.copytree(repo, workspace, symlinks=True, ignore=shutil.ignore_patterns(".git"))
    # Do not load project MCP/configuration or pass tokens to the agent.
    current = fetch_issue(target, number, root)
    if not eligible(current, label) or input_digest(current) != digest:
        return Outcome("blocked", "Issue changed before dispatch")
    bash_denied = run_claude(workspace, prompt_for(target, current), root / "agent.log", timeout, backend)
    patch = stage_patch(repo, workspace, target)
    if not patch:
        if bash_denied:
            raise WorkError("Bash permission denied and no patch produced; inspect the local trace")
        return Outcome("no_changes", "Agent produced no authorized changes")
    artifact = root / "changes.patch"
    artifact.write_bytes(patch)
    try:
        markdown = staged_markdown(repo, base_sha)
    except (WorkError, ValueError, OSError, ImportError, RecursionError, subprocess.SubprocessError):
        markdown = {"incomplete": True}
    if markdown and (markdown.get("incomplete") or markdown["broken"]):
        detail = "Markdown check incomplete" if markdown.get("incomplete") else "Broken Markdown links"
        if bash_denied:
            detail += f"; {BASH_DENIED}"
        return Outcome("blocked" if publish else "prepared", detail + "; local patch only", str(artifact), markdown)
    if bash_denied:
        return Outcome("blocked" if publish else "prepared", BASH_WARNING, str(artifact), markdown)
    if not publish:
        return Outcome("prepared", "Scoped patch prepared; repository tests are agent-reported", str(artifact), markdown)
    # As in approve(): the pinned name may still exist, unchanged, after the default branch switched.
    if default_branch(target, root) != base:
        return Outcome("blocked", DEFAULT_CHANGED, str(artifact), markdown)
    identity = git_identity(root)
    git([*identity, "commit", "--no-gpg-sign", "-m", f"Implement issue #{number}"], repo)
    intent["commit_sha"] = git(["rev-parse", "HEAD"], repo).decode().strip()
    evidence.write_text(json.dumps(intent, indent=2), encoding="utf-8")
    result = publish_draft(repo, target, number, base, base_sha, digest, label, commit=intent["commit_sha"])
    # A blocked or uncertain publication keeps the local patch reviewable (work-refresh binds to it).
    return replace(result, artifact=result.artifact or str(artifact), markdown=markdown)


def git_identity(root: Path) -> list[str]:
    identity = {k: command(["git", "config", "--global", "--get", k], cwd=root, env=host_env()).decode().strip()
                for k in ("user.name", "user.email")}
    return ["-c", f"user.name={identity['user.name']}", "-c", f"user.email={identity['user.email']}"]
