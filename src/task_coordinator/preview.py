"""Explainable read-only rule preview."""
from task_coordinator.core import Rule, WorkItem


def preview(items: list[WorkItem], rules: list[Rule]) -> list[dict[str, object]]:
    """Explain every matching rule and preserve unmatched issues."""
    result = []
    for item in items:
        matches = [
            {"rule": rule.name, "action": rule.action,
             "reason": f"status={rule.status}; required labels={sorted(rule.required_tags)}"}
            for rule in rules
            if item.status == rule.status and rule.required_tags <= item.tags
        ]
        result.append({
            "id": item.external_id, "status": item.status, "labels": sorted(item.tags),
            "title": item.title,
            "suggested_actions": [m["action"] for m in matches], "matches": matches,
        })
    return result
