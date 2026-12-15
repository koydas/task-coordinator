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
- `src/task_coordinator/cli.py`: discovery, preview, simulation, local work and journal inspection CLI.
- `src/task_coordinator/journal.py`: transactional simulated attempts and leases in SQLite.
- `src/task_coordinator/scheduler.py`, `scheduling_types.py`: provider-neutral candidate ordering, conflicts and limits.
- `src/task_coordinator/simulation.py`, `github_preview.py`: normalized preview-to-candidate adapter and no-op round orchestration.
- `config/rules.example.json`: preview rule schema example.
- `config/work.example.json`, `work_policy.py`: trusted work authorization and bounds.
- `work.py`, `work_journal.py`: bounded foreground dispatcher and separate real journal.
- `work_adapter.py`, packaged implementation skill: isolated Claude Code execution (Claude or local Ollama), trusted Git patch gate and optional draft PR publishing.
- `src/task_coordinator/dashboard.py`: render a completed preview offline as static HTML.
- `src/task_coordinator/site_shell.py`: generated shared site-kit shell.
- `src/task_coordinator/dashboard_style.py`: dashboard-specific styles.
- `.github/workflows/dashboard.yml`: scheduled public read-only preview and Pages publishing.
- `tests/`: tests for matching, discovery and preview.
- `.github/workflows/ci.yml`: pytest and Ruff on pushes and PRs.

## Extension boundaries

- Source adapters return normalized snapshots; they do not own rules.
- Rules return eligible action identities and explanations; they do not call APIs.
- Scheduler and journal implement local simulated reservations, bounded attempts and capacity. Real work never uses simulated lease expiry; its own journal blocks uncertain targets without automatic retry.
- The first Claude Code adapter executes explicit operations and reports structured outcomes and evidence; The model-provider selection lives in `agent_backend.py`; it has no authority to change the repository scope or publication policy. Additional adapters remain planned.
- External transitions must be authorized and applied through provider adapters.
- Keep software-specific workflows and agent details outside the core.

Before adding an external side effect, test the reservation, authorization, isolation, failure and reconciliation contracts. See [architecture](architecture.md) and [ADRs](adr/README.md).

Do not commit tokens, proprietary tickets or customer information.

## Current behavior and limits

See [simulation](simulation.md) and [GitHub provider](github-provider.md) for current discovery behavior. Preview reads the actual JSON rules; it never calls agents, modifies issues or persists execution state. The separate `simulate` command persists simulation-only attempts. See [scheduling simulation](scheduling-simulation.md). See [dashboard guide](dashboard.md) to render the preview offline. [Operating guide](operations.md) documents live work and its Mac prerequisites; tests use mocked providers/agent effects and real local Git, never live agents.
