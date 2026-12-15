# Development and testing

## Setup

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
pytest
ruff check .
task-coordinator --version
task-coordinator issues koydas/task-coordinator
task-coordinator preview koydas --all --rules config/rules.example.json
```

## Repository layout

- `src/task_coordinator/core.py`: pure rule evaluation.
- `src/task_coordinator/github.py`: paginated read-only GitHub discovery.
- `src/task_coordinator/preview.py`: explainable rule simulation.
- `src/task_coordinator/cli.py`: discovery, preview, simulation and local journal inspection CLI.
- `src/task_coordinator/journal.py`: transactional simulated attempts and leases in SQLite.
- `src/task_coordinator/scheduler.py`, `scheduling_types.py`: provider-neutral candidate ordering, conflicts and limits.
- `src/task_coordinator/simulation.py`, `github_preview.py`: normalized preview-to-candidate adapter and no-op round orchestration.
- `config/rules.example.json`: current rule schema example.
- `src/task_coordinator/dashboard.py`: render a completed preview offline as static HTML.
- `src/task_coordinator/site_shell.py`: generated shared site-kit shell.
- `src/task_coordinator/dashboard_style.py`: dashboard-specific styles.
- `.github/workflows/dashboard.yml`: scheduled public read-only preview and Pages publishing.
- `tests/`: tests for matching, discovery and preview.
- `.github/workflows/ci.yml`: pytest and Ruff on pushes and PRs.

## Extension boundaries

- Source adapters return normalized snapshots; they do not own rules.
- Rules return eligible action identities and explanations; they do not call APIs.
- Scheduler and journal implement local simulated reservations, bounded attempts and capacity. Do not enable real actions until separate trusted execution and reconciliation boundaries exist.
- Planned action adapters execute explicit operations and report structured outcomes and evidence.
- External transitions must be authorized and applied through provider adapters.
- Keep software-specific workflows and agent details outside the core.

Before adding an external side effect, test the reservation, authorization, isolation, failure and reconciliation contracts. See [architecture](architecture.md) and [ADRs](adr/README.md).

Do not commit tokens, proprietary tickets or customer information.

## Current behavior and limits

See [simulation](simulation.md) and [GitHub provider](github-provider.md) for current discovery behavior. Preview reads the actual JSON rules; it never calls agents, modifies issues or persists execution state. The separate `simulate` command persists simulation-only attempts. See [scheduling simulation](scheduling-simulation.md). See [dashboard guide](dashboard.md) to render the preview offline.
