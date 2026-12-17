"""Trusted local work policy; independent of repository instructions and ticket text."""
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from task_coordinator.configuration import load_config

REPOSITORY = re.compile(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+")
PROTECTED_NAMES = {
    "agents.md", "claude.md", "skill.md", "pyproject.toml", "package.json", "package-lock.json",
    "pnpm-lock.yaml", "yarn.lock", "poetry.lock", "uv.lock", "pipfile", "pipfile.lock", "dockerfile",
    "cargo.toml", "cargo.lock", "go.mod", "go.sum", "gemfile", "gemfile.lock", "global.json",
    "directory.build.props", "directory.build.targets", "directory.packages.props",
}


def valid_path(path: str) -> bool:
    """Reject absolute/traversal paths and ambiguous control characters."""
    return (
        isinstance(path, str) and bool(path) and not any(ord(c) < 32 or ord(c) == 127 for c in path)
        and all(part not in {"", ".", ".."} for part in path.rstrip("/").split("/"))
        and not path.startswith("/") and "\\" not in path
    )


def protected(path: str) -> bool:
    parts = path.lower().split("/")
    name = parts[-1]
    return (
        any(p.startswith(".") or p in {"config", "skills", "secrets", "credentials"} for p in parts)
        or any(parts[i:i + 2] == ["docs", "adr"] for i in range(len(parts) - 1))
        or name in PROTECTED_NAMES or name.startswith(("requirements", "dockerfile", "compose"))
        or name.endswith((".lock", ".csproj", ".fsproj", ".sln", ".pem", ".key", ".pfx", ".p12", ".crt"))
    )


@dataclass(frozen=True)
class Target:
    repository: str
    allowed_paths: tuple[str, ...]
    verified_label: str | None = None
    workflow_drafts: bool = False

    def permits(self, path: str) -> bool:
        return valid_path(path) and not protected(path) and any(
            path.startswith(prefix) if prefix.endswith("/") else path == prefix for prefix in self.allowed_paths
        )


@dataclass(frozen=True)
class WorkPolicy:
    targets: tuple[Target, ...]
    ready_label: str
    max_active: int
    max_tickets: int
    poll_seconds: int
    timeout_seconds: int


def policy_data(policy: WorkPolicy) -> dict:
    """Keep historical validation and queued retry digests when drafts are disabled."""
    data = asdict(policy)
    for target in data["targets"]:
        if not target["workflow_drafts"]:
            del target["workflow_drafts"]
    return data


def load_policy(path: Path) -> WorkPolicy:
    data = load_config(path)
    fields = {"repositories", "ready_label", "max_active", "max_tickets", "poll_seconds", "timeout_seconds"}
    if not isinstance(data, dict) or data.keys() != fields:
        raise ValueError("Expected exactly the documented work policy keys")
    targets = []
    if not isinstance(data["repositories"], list) or not data["repositories"]:
        raise ValueError("Explicitly authorize at least one repository")
    for row in data["repositories"]:
        if not isinstance(row, dict) or row.keys() - {"verified_label", "workflow_drafts"} != {"repository", "allowed_paths"}:
            raise ValueError("Each target needs repository and allowed_paths")
        repo, paths = row["repository"], row["allowed_paths"]
        if not isinstance(repo, str) or not REPOSITORY.fullmatch(repo) or repo.split("/")[1] in {".", ".."}:
            raise ValueError("Expected an exact GitHub owner/repository")
        if not isinstance(paths, list) or not paths or not all(valid_path(p) and not protected(p.rstrip("/"))
                                                              for p in paths):
            raise ValueError("Expected explicit, non-protected path prefixes or exact files")
        label = row.get("verified_label")
        if label is not None and (not isinstance(label, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,50}", label)
                                  or label.lower() == str(data["ready_label"]).lower()):
            raise ValueError("Expected a distinct verified_label using letters, digits, underscores or hyphens")
        drafts = row.get("workflow_drafts", False)
        if type(drafts) is not bool:
            raise ValueError("workflow_drafts must be a boolean")
        targets.append(Target(repo.lower(), tuple(paths), label, drafts))
    if len({t.repository for t in targets}) != len(targets):
        raise ValueError("Duplicate repository authorization")
    if not isinstance(data["ready_label"], str) or not data["ready_label"].strip():
        raise ValueError("Expected a nonempty readiness label")
    for name, low, high in (("max_active", 1, 4), ("max_tickets", 1, 20), ("poll_seconds", 10, 3600),
                            ("timeout_seconds", 60, 3600)):
        if type(data[name]) is not int or not low <= data[name] <= high:
            raise ValueError(f"{name} must be an integer between {low} and {high}")
    return WorkPolicy(tuple(targets), data["ready_label"], data["max_active"], data["max_tickets"],
                      data["poll_seconds"], data["timeout_seconds"])
