"""Dashboard contract: distinguish suggestions from execution and escape public data."""
import hashlib
import unittest
import tempfile
from pathlib import Path

from task_coordinator.dashboard import render_dashboard
from task_coordinator.journal import SimulationJournal
from task_coordinator.scheduling_types import Limits
from task_coordinator.simulation import run_simulation
from task_coordinator.site_shell import SK_FILE_HASHES, SK_FILES


class DashboardTests(unittest.TestCase):
    def test_complete_preview(self):
        report = {"issues_scanned": 2, "results": [
            {"id": "koydas/one#1", "status": "open", "title": "Fix <img> rendering", "labels": ["<script>"], "suggested_actions": ["analyze"],
             "matches": [{"action": "analyze", "rule": "review", "reason": "status=open"}]},
            {"id": "koydas/two#2", "status": "open", "labels": [], "suggested_actions": [], "matches": []},
        ]}
        page = render_dashboard(report, "2026-12-15T13:00:00")
        for value in ("50% match rate", "No actions executed", "Not enabled", "No match",
                      "https://github.com/koydas/one/issues/1", "&lt;script&gt;", "Fix &lt;img&gt; rendering",
                      "Match rate"):
            self.assertIn(value, page)
        self.assertNotIn("<script>", page)

    def test_empty_and_incomplete(self):
        page = render_dashboard({"issues_scanned": 0, "results": []}, "2026-12-15T13:00:00")
        self.assertIn("No issues to evaluate", page)
        with self.assertRaises(ValueError):
            render_dashboard({"issues_scanned": 2, "results": []}, "2026-12-15T13:00:00")

    def test_shared_kit_files(self):
        for name, content in SK_FILES.items():
            self.assertEqual(hashlib.sha256(content.encode()).hexdigest(), SK_FILE_HASHES[name])

    def test_dashboard_shows_only_simulated_execution(self):
        report = {"issues_scanned": 1, "results": [
            {"id": "Koydas/One#1", "status": "open", "labels": ["ai-ready"], "suggested_actions": ["analyze"],
             "matches": [{"action": "analyze", "rule": "review", "reason": "status=open"}]},
        ]}
        with tempfile.TemporaryDirectory() as directory:
            simulated = run_simulation(report, SimulationJournal(Path(directory) / "sim.sqlite"),
                                       Limits(), clock=lambda: 100)
        page = render_dashboard(report, "2026-12-15T13:00:00", simulated)
        for value in ("Scheduling simulation", "Simulated completions", "Reserved this round",
                      "No actions executed", "No-op reservations", "Not enabled",
                      "https://github.com/koydas/one/issues/1", '>Simulated</span>'):
            self.assertIn(value, page)
        simulated["preview_digest"] = "not the same"
        with self.assertRaises(ValueError):
            render_dashboard(report, "2026-12-15T13:00:00", simulated)
