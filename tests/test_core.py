"""Rules are deterministic and do not mutate work items."""
from task_coordinator.core import Rule, WorkItem, matching_actions


def test_rule_matches_status_and_tags() -> None:
    item = WorkItem("azure-devops", "42", "Ready", frozenset({"ai", "backend"}))
    rules = [Rule("develop", "Ready", frozenset({"ai"}), "analyze"), Rule("skip", "Done", frozenset(), "close")]
    assert matching_actions(item, rules) == ["analyze"]


def test_missing_tag_does_not_match() -> None:
    item = WorkItem("azure-devops", "42", "Ready", frozenset())
    assert matching_actions(item, [Rule("develop", "Ready", frozenset({"ai"}), "analyze")]) == []
