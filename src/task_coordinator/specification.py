"""Structural checks for explicitly requested local workflow attempts."""

import hashlib
import json
from dataclasses import asdict

from task_coordinator.work_adapter import WorkError, eligible, input_digest
from task_coordinator.work_policy import WorkPolicy
from task_coordinator.workflow import Profile


def workflow_event(row: dict) -> dict | None:
    for event in row.get("reviews", []):
        if event["phase"] in {"spec_passed", "rearmed"}:
            return event["evidence"].get("workflow")
    return None


def require_profile(profiles, repository):
    profile = profiles.get(repository)
    if not profile or "verify" not in profile.actions or not profile.sections:
        raise WorkError("Require a bound profile with required_sections and verification")
    return profile


def binding(profile: Profile, policy: WorkPolicy) -> dict:
    data = [asdict(policy), profile.name, profile.actions, sorted(profile.tags), profile.sections]
    return {
        "profile": profile.name,
        "config_sha256": hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest(),
    }


def check_spec(issue: dict, profile: Profile, policy: WorkPolicy) -> dict:
    try:
        from markdown_it import MarkdownIt
    except ImportError:
        raise WorkError("Install the work extra for Markdown checks") from None

    if not eligible(issue, policy.ready_label) or not profile.tags.issubset(label["name"] for label in issue["labels"]):
        raise WorkError("Issue not eligible for this profile")
    tokens = MarkdownIt().parse(issue["body"])
    required = {section.casefold() for section in profile.sections}
    seen, filled = set(), set()
    current = None
    quoted = 0
    for index, token in enumerate(tokens):
        if token.type.startswith("blockquote_"):
            quoted += token.nesting
        if token.type == "heading_open" and token.level == 0:
            current = tokens[index + 1].content.strip().casefold()
            if current in required and current in seen:
                raise WorkError("Duplicate required specification section")
            seen.add(current)
        elif (
            not quoted and token.type == "inline" and current in required and tokens[index - 1].type == "paragraph_open"
        ):
            text = "".join(c.content for c in token.children if c.type in {"text", "code_inline"})
            if text.strip().casefold() not in {"", "[ ]", "[x]"}:
                filled.add(current)
    if required - filled:
        raise WorkError("Missing or empty specification sections: " + ", ".join(sorted(required - filled)))
    return {**binding(profile, policy), "input_digest": input_digest(issue), "sections": list(profile.sections)}
