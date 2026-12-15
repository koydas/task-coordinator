"""Deterministic work-item rule evaluation; no provider-specific dependencies."""
from dataclasses import dataclass


@dataclass(frozen=True)
class WorkItem:
    source: str
    external_id: str
    status: str
    tags: frozenset[str]
    title: str | None = None


@dataclass(frozen=True)
class Rule:
    name: str
    status: str
    required_tags: frozenset[str]
    action: str


def matching_actions(item: WorkItem, rules: list[Rule]) -> list[str]:
    """Return actions whose status and tag requirements match the item."""
    return [rule.action for rule in rules if item.status == rule.status and rule.required_tags <= item.tags]
