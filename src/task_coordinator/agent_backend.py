"""Select Claude Code's model provider without changing the repository execution policy."""
import json
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

OLLAMA_URL = "http://127.0.0.1:11434"
CLAUDE_MIN_VERSION = (2, 1, 345)
CLAUDE_FLAGS = [
    "-p", "--safe-mode", "--setting-sources", "", "--strict-mcp-config",
    "--mcp-config", '{"mcpServers":{}}', "--no-chrome", "--disable-slash-commands",
    "--tools", "Read,Edit,Write,Glob,Grep,Bash", "--disallowedTools", "mcp__*",
    "--permission-mode", "dontAsk", "--permission-prompts", "none",
    "--no-session-persistence", "--output-format", "stream-json", "--verbose", "--max-turns", "40",
]


@dataclass(frozen=True)
class AgentBackend:
    """Explicit per-session backend/model; no fallback to another engine."""

    engine: str = "claude"
    model: str | None = None

    def __post_init__(self):
        if self.engine not in {"claude", "ollama"}:
            raise ValueError("Expected engine claude or ollama")
        if self.model is not None and (
            not isinstance(self.model, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}", self.model)
        ):
            raise ValueError("Invalid model name")
        if self.engine == "ollama":
            if not self.model or "cloud" in self.model.lower() or "/" in self.model:
                raise ValueError("Ollama requires an explicit local model tag from ollama list (no cloud tags)")
            if ":" not in self.model:
                object.__setattr__(self, "model", self.model + ":latest")

    @property
    def max_parallel(self) -> int:
        """One local inference at a time to limit Mac memory pressure."""
        return 1 if self.engine == "ollama" else 4


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


def ollama_json(path: str, body: dict | None = None) -> dict:
    """Only the local Ollama server, no proxy, remote URL or redirects."""
    request = Request(OLLAMA_URL + path, data=json.dumps(body).encode() if body is not None else None,
                      headers={"Content-Type": "application/json"})
    with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=10) as response:
        return json.loads(response.read(4 * 1024 * 1024))


def verify_ollama(backend: AgentBackend) -> None:
    """Reject unavailable, cloud-backed or non-tool-capable local model manifests."""
    try:
        installed = ollama_json("/api/tags").get("models", [])
        matches = [m for m in installed if m.get("name") == backend.model]
        if (len(matches) != 1 or matches[0].get("size", 0) < 1024 * 1024
                or matches[0].get("remote_host") or matches[0].get("remote_model")):
            raise ValueError("Select an installed local model from ollama list; no automatic pulls")
        detail = ollama_json("/api/show", {"model": backend.model})
        if detail.get("remote_host") or detail.get("remote_model") or "tools" not in detail.get("capabilities", []):
            raise ValueError("Selected model must be local and support tool calling")
    except (OSError, TypeError, KeyError, AttributeError) as exc:
        raise ValueError("Ollama unavailable or invalid response; check the local server and model") from exc


def claude_env(backend: AgentBackend, base_env: dict[str, str]) -> dict[str, str]:
    """Use the existing Claude login or route all model aliases to the exact local tag."""
    env = {**base_env, "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
           "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}
    if backend.engine == "ollama":
        env.update(ANTHROPIC_BASE_URL=OLLAMA_URL, ANTHROPIC_AUTH_TOKEN="ollama", ANTHROPIC_API_KEY="",
                   ANTHROPIC_MODEL=backend.model, ANTHROPIC_DEFAULT_HAIKU_MODEL=backend.model,
                   ANTHROPIC_DEFAULT_SONNET_MODEL=backend.model, ANTHROPIC_DEFAULT_OPUS_MODEL=backend.model,
                   ANTHROPIC_SMALL_FAST_MODEL=backend.model)
    return env


def claude_settings(workspace: Path) -> dict:
    """Trusted settings, outside repository control; no broad Bash allow rule."""
    return {
        "disableAllHooks": True,
        "autoMemoryEnabled": False,
        "permissions": {
            "allow": ["Edit(*)", "Write(*)"],
            "deny": ["WebFetch", "WebSearch", "mcp__*", "Agent"],
            "blockReadsOutsideWorkingDirectories": True,
            "blockWritesOutsideWorkingDirectories": True,
            "disableBypassPermissionsMode": "disable",
            "denyInsteadOfPrompting": True,
        },
        "sandbox": {
            "enabled": True, "failIfUnavailable": True, "allowUnsandboxedCommands": False,
            "autoAllowBashIfSandboxed": True, "excludedCommands": [],
            "network": {"allowedDomains": [], "strictAllowlist": True,
                        "allowAllUnixSockets": False, "allowLocalBinding": False},
            "filesystem": {"allowWrite": [], "denyRead": [
                "~/.ssh", "~/.aws", "~/.config/gh", "~/.git-credentials", "~/.claude", "~/.ollama",
                str(workspace.parent / "trusted"), str(workspace.parent / "intent.json"),
            ]},
        },
    }


def claude_command(backend: AgentBackend, workspace: Path) -> list[str]:
    args = ["claude", *CLAUDE_FLAGS, "--settings", json.dumps(claude_settings(workspace))]
    if backend.model:
        args.extend(["--model", backend.model])
    return args


def check_version(raw: str) -> None:
    match = re.match(r"\s*(\d+)\.(\d+)\.(\d+)", raw)
    if not match or tuple(map(int, match.groups())) < CLAUDE_MIN_VERSION:
        raise ValueError("Update Claude Code to 2.1.345 or newer for the required permission controls")
