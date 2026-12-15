"""Pure, read-only preview of rule matches for GitHub issues."""
from task_coordinator.core import Rule, WorkItem, matching_actions


def preview(items: list[WorkItem], rules: list[Rule]) -> list[dict[str, object]]:
    """Return suggested actions per issue without invoking any action."""
    return [
        {"id": item.external_id, "status": item.status, "labels": sorted(item.tags),
         "suggested_actions": matching_actions(item, rules)}
        for item in items
    ]
