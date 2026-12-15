"""Explainable rule simulation remains side-effect-free."""
from task_coordinator.core import Rule, WorkItem
from task_coordinator.preview import preview


def test_preview_includes_reasons_and_unmatched_issues() -> None:
    items = [
        WorkItem("github", "koydas/example#1", "open", frozenset({"ai-ready"})),
        WorkItem("github", "koydas/example#2", "open", frozenset({"bug"})),
    ]
    rules = [Rule("analyze-ai-issue", "open", frozenset({"ai-ready"}), "analyze")]
    result = preview(items, rules)
    assert result[0]["suggested_actions"] == ["analyze"]
    assert result[0]["matches"] == [
        {"rule": "analyze-ai-issue", "action": "analyze",
         "reason": "status=open; required labels=['ai-ready']"}
    ]
    assert result[1]["suggested_actions"] == []
    assert result[1]["matches"] == []
