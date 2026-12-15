"""Durable scheduling is bounded, conflict-aware and restart-safe in simulation."""
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from task_coordinator.journal import SimulationJournal
from task_coordinator.scheduler import schedule
from task_coordinator.scheduling_types import Candidate, Limits
from task_coordinator.simulation import run_simulation


def candidate(number: int, repo: str = "a", priority: int = 0, rule: str = "r") -> Candidate:
    target = f"koydas/{repo}"
    return Candidate("github", f"{target}#{number}", target, rule, "analyze", "open:ai-ready", priority)


class SchedulingTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "journal.sqlite"
        self.journal = SimulationJournal(self.path)

    def test_capacity_and_stable_priority(self):
        result = schedule([candidate(1), candidate(2, priority=10), candidate(3, "b"), candidate(4, "c")],
                          self.journal, Limits(max_active=2), lambda: 100)
        self.assertEqual([r.work_item for r in result], ["koydas/a#2", "koydas/a#1", "koydas/b#3", "koydas/c#4"])
        self.assertEqual([r.reason for r in result], ["reserved", "target_capacity", "reserved", "global_capacity"])

    def test_restart_deduplication_and_completion(self):
        c = candidate(1)
        initial = self.journal.reserve(c, Limits(), 100)
        self.assertEqual(initial.attempt_number, 1)
        restarted = SimulationJournal(self.path)
        self.assertEqual(restarted.reserve(c, Limits(), 101).reason, "already_reserved")
        self.assertTrue(restarted.finish(initial.attempt_id, 102))
        self.assertFalse(restarted.finish(initial.attempt_id, 103))
        self.assertEqual(restarted.reserve(c, Limits(), 104).reason, "already_simulated")
        self.assertEqual(len(restarted.history()), 1)

    def test_expired_leases_and_frozen_budget(self):
        c = candidate(1)
        first = self.journal.reserve(c, Limits(max_attempts=2, lease_seconds=5), 100)
        self.assertFalse(self.journal.finish(first.attempt_id, 105))
        second = SimulationJournal(self.path).reserve(c, Limits(max_attempts=9, lease_seconds=5), 106)
        self.assertEqual(second.attempt_number, 2)
        self.assertEqual(self.journal.reserve(c, Limits(max_attempts=9), 111).reason, "attempt_limit")
        self.assertEqual([r["state"] for r in self.journal.history()], ["lease_expired", "lease_expired"])

    def test_conflicts_and_active_work_item(self):
        first = candidate(1)
        other = candidate(1, rule="different")
        decisions = schedule([first, other], self.journal, Limits(), lambda: 100)
        self.assertEqual(decisions[0].reason, "conflicting_rules")
        self.assertEqual(self.journal.history(), [])
        self.journal.reserve(first, Limits(), 100)
        self.assertEqual(self.journal.reserve(other, Limits(), 101).reason, "work_item_active")

    def test_concurrent_reservations_share_global_capacity(self):
        def reserve(n):
            return SimulationJournal(self.path).reserve(candidate(n, f"repo{n}"), Limits(max_active=1), 100)
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(reserve, range(1, 5)))
        self.assertEqual(sum(r.reason == "reserved" for r in results), 1)
        self.assertEqual(len(self.journal.history()), 1)

    def test_simulation_round_and_unrelated_label_change(self):
        report = {"issues_scanned": 2, "results": [
            {"id": f"koydas/a#{n}", "status": "open", "labels": ["ai-ready"], "suggested_actions": ["analyze"],
             "matches": [{"rule": "r", "action": "analyze", "reason": "status=open; required labels=['ai-ready']"}]}
            for n in (1, 2)
        ]}
        first = run_simulation(report, self.journal, Limits(), clock=lambda: 100)
        self.assertEqual([d["state"] for d in first["decisions"]], ["simulated_success", "skipped"])
        report["results"][0]["labels"].append("unrelated")
        report["results"][0]["title"] = "Changed display title"
        second = run_simulation(report, SimulationJournal(self.path), Limits(), clock=lambda: 101)
        self.assertEqual([d["reason"] for d in second["decisions"]], ["already_simulated", "reserved"])
        self.assertEqual([r["state"] for r in self.journal.history()], ["simulated_success", "simulated_success"])

    def test_case_equivalent_references_deduplicate_across_restart(self):
        def report(ref, rule="r"):
            return {"issues_scanned": 1, "results": [
                {"id": ref, "status": "open", "labels": ["ai-ready"], "suggested_actions": ["analyze"],
                 "matches": [{"rule": rule, "action": "analyze", "reason": "open:ai-ready"}]},
            ]}

        lower = report("koydas/task-coordinator#1")
        first = run_simulation(lower, self.journal, Limits(), clock=lambda: 100)
        self.assertEqual(first["decisions"][0]["state"], "simulated_success")
        upper = report("Koydas/Task-Coordinator#1")
        second = run_simulation(upper, SimulationJournal(self.path), Limits(), clock=lambda: 101)
        self.assertEqual(second["decisions"][0]["reason"], "already_simulated")
        self.assertEqual(second["decisions"][0]["work_item"], "koydas/task-coordinator#1")
        self.assertEqual(upper["results"][0]["id"], "Koydas/Task-Coordinator#1")
        self.assertEqual(len(self.journal.history()), 1)

    def test_case_equivalent_targets_and_work_items_share_capacity(self):
        def report(ref, rule="r"):
            return {"issues_scanned": 1, "results": [
                {"id": ref, "status": "open", "labels": ["ai-ready"], "suggested_actions": ["analyze"],
                 "matches": [{"rule": rule, "action": "analyze", "reason": "open:ai-ready"}]},
            ]}

        first = run_simulation(report("Koydas/A#1"), self.journal, Limits(), reserve_only=True, clock=lambda: 100)
        self.assertEqual(first["decisions"][0]["target"], "koydas/a")
        same = run_simulation(report("koydas/a#1", "different"), self.journal, Limits(), clock=lambda: 101)
        self.assertEqual(same["decisions"][0]["reason"], "work_item_active")
        other = run_simulation(report("KOYDAS/a#2"), self.journal, Limits(), clock=lambda: 101)
        self.assertEqual(other["decisions"][0]["reason"], "target_capacity")
        self.assertEqual(len(self.journal.history()), 1)

    def test_duplicate_case_aliases_rejected_before_reserving(self):
        report = {"issues_scanned": 2, "results": [
            {"id": ref, "status": "open", "labels": ["ai-ready"], "suggested_actions": ["analyze"],
             "matches": [{"rule": "r", "action": "analyze", "reason": "open:ai-ready"}]}
            for ref in ("koydas/a#1", "Koydas/A#1")
        ]}
        with self.assertRaises(ValueError):
            run_simulation(report, self.journal, Limits(), clock=lambda: 100)
        self.assertEqual(self.journal.history(), [])
