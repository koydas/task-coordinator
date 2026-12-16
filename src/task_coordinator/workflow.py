"""Private forecast only. No adapters, credentials or execution entry points."""

from dataclasses import dataclass
from pathlib import Path

from task_coordinator.configuration import load_config
from task_coordinator.core import Rule, WorkItem, matching_actions
from task_coordinator.work_policy import WorkPolicy

# Dependencies describe the reference actions, never a dispatch order in core.
PREREQUISITES = {
    "validate-spec": set(),
    "implement": {"validate-spec"},
    "verify": {"implement"},
    "publish-draft": {"verify"},
    "review": {"publish-draft"},
    "transition": {"review"},
    "observe-acceptance": {"publish-draft"},
}


@dataclass(frozen=True)
class Profile:
    name: str
    actions: tuple[str, ...]
    tags: frozenset[str]
    sections: tuple[str, ...] = ()


def load_workflow(path: Path, policy: WorkPolicy) -> dict[str, Profile]:
    if path.suffix.lower() not in {".yaml", ".yml"}:
        raise ValueError("Workflow profiles require .yaml or .yml")
    data = load_config(path)
    if not isinstance(data, dict) or data.keys() != {"version", "profiles", "repositories"}:
        raise ValueError("Expected version, profiles and repositories")
    if type(data["version"]) is not int or data["version"] != 1:
        raise ValueError("Unsupported workflow version")
    for key in ("profiles", "repositories"):
        if not isinstance(data[key], dict) or not data[key]:
            raise ValueError(f"Expected nonempty {key} mapping")
    profiles = {}
    for name, spec in data["profiles"].items():
        if (
            not name.strip()
            or not isinstance(spec, dict)
            or spec.keys() - {"required_sections"} != {"actions", "required_tags"}
        ):
            raise ValueError("Expected named profile with actions and required_tags")
        tags, actions = spec["required_tags"], spec["actions"]
        sections = spec.get("required_sections", [])
        for values in (tags, actions, sections):
            if not isinstance(values, list) or not all(isinstance(v, str) and v.strip() for v in values):
                raise ValueError("Expected lists of nonempty strings")
            if len(set(values)) != len(values):
                raise ValueError("Duplicate action, tag or section")
        if any(s != s.strip() for s in sections) or len({s.casefold() for s in sections}) != len(sections):
            raise ValueError("Expected distinct trimmed section names")
        if not actions:
            raise ValueError("Empty action list")
        for index, action in enumerate(actions):
            if action not in PREREQUISITES or not PREREQUISITES[action].issubset(actions[:index]):
                raise ValueError(f"Unknown action or missing prerequisite for {action}")
        profiles[name] = Profile(name, tuple(actions), frozenset(tags), tuple(sections))
    authorized = {target.repository for target in policy.targets}
    result = {}
    for repo, name in data["repositories"].items():
        repo = repo.lower()
        if repo not in authorized or repo in result:
            raise ValueError("Unauthorized or duplicate workflow repository")
        if not isinstance(name, str) or name not in profiles:
            raise ValueError("Unknown workflow profile")
        result[repo] = profiles[name]
    return result


def forecast(policy: WorkPolicy, profiles: dict[str, Profile], items: list[tuple[str, WorkItem]], rows: list[dict]):
    seen = {row["issue"] for row in rows}
    unknown = {row["target"] for row in rows if row["state"] == "unknown"}
    running = [row["target"] for row in rows if row["state"] == "running"]
    selected = set()
    plans = []
    for repo, item in sorted(items, key=lambda pair: (pair[0], int(pair[1].external_id.split("#")[1]))):
        profile = profiles[repo]
        rule = Rule(profile.name, "open", profile.tags | {policy.ready_label}, profile.actions[0])
        actions = matching_actions(item, [rule])
        next_action = None
        if repo in unknown:
            reason = "Unknown outcome · reconcile first"
        elif item.external_id in seen:
            reason = "Previously attempted · inspect history"
        elif item.status != "open":
            reason = "Issue is not open"
        elif not actions:
            reason = "Missing labels: " + ", ".join(sorted(rule.required_tags - item.tags))
        elif repo in running or repo in selected:
            reason = "Waiting · one per repository"
        elif len(running) + len(selected) >= policy.max_active:
            reason = "Waiting · global capacity"
        elif len(selected) >= policy.max_tickets:
            reason = "Waiting · session limit"
        else:
            reason = "Eligible for planning"
            next_action = actions[0]
            selected.add(repo)
        plans.append(
            {
                "issue": item.external_id,
                "profile": profile.name,
                "actions": profile.actions,
                "next": next_action,
                "reason": reason,
            }
        )
    return plans
