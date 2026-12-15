"""Preview is deterministic and has no external side effects."""
from task_coordinator.core import Rule, WorkItem
from task_coordinator.preview import preview


def test_preview_includes_matching_and_unmatched_issues() -> None:
    items = [
        WorkItem("github", "koydas/example#1", "open", frozenset({"ai-ready"})),
        WorkItem("github", "koydas/example#2", "open", frozenset({"bug"})),
    ]
    rules = [Rule("analyze-ai-issue", "open", frozenset({"ai-ready"}), "analyze")]
    assert preview(items, rules) == [
        {"id": "koydas/example#1", "status": "open", "labels": ["ai-ready"], "suggested_actions": ["analyze"]},
        {"id": "koydas/example#2", "status": "open", "labels": ["bug"], "suggested_actions": []},
    ]
