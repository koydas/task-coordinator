"""Deterministic simulated scheduling; no provider or execution adapter dependencies."""
from collections import defaultdict
from collections.abc import Callable

from task_coordinator.journal import SimulationJournal
from task_coordinator.scheduling_types import Candidate, Decision, Limits


def schedule(
    candidates: list[Candidate], journal: SimulationJournal, limits: Limits, clock: Callable[[], int],
) -> list[Decision]:
    """Reserve one round, highest priority first; do not guess between matching rules."""
    groups = defaultdict(list)
    for candidate in candidates:
        groups[(candidate.source, candidate.work_item)].append(candidate)
    ordered = sorted(
        groups.values(),
        key=lambda group: (-max(c.priority for c in group), group[0].source, group[0].work_item),
    )
    results = []
    for group in ordered:
        candidate = min(group, key=lambda c: (c.target, c.rule, c.action, c.activation))
        if len(group) != 1:
            results.append(Decision(candidate.source, candidate.work_item, candidate.target, None, "conflicting_rules"))
        else:
            results.append(journal.reserve(candidate, limits, clock()))
    return results
