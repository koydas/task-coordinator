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

## Regression test for denied Bash commands

During the macOS pilot on [repo-orchestrator #13](https://github.com/koydas/repo-orchestrator/issues/13), Claude finished a documentation change after a Bash permission denial. The adapter treated any entry in `permission_denials` as a failed run and stopped before validating the diff. The coordinator recorded `failed` and produced no patch.

On the second run, Claude reported success after a denied link check. The coordinator preserved the scoped patch with a warning. Independent documentation tests found a broken relative link in a quoted README excerpt. The link was relative to the original repository and resolved incorrectly in the new document. Compare new failures with the same tests on the unchanged base using the same dependencies.

The [pilot report](mac-pilot.md) records all three live outcomes and the separate target test results. The coordinator tests below use no live accounts.

Run the regression checks offline with synthetic events and a temporary Git repository.

```bash
pytest -q tests/test_agent_backend.py tests/test_work.py -k bash_denial
```

- The adapter requires a single successful result. Only Bash denials qualify for local review. Mixed denials, malformed records and incomplete runs fail.
- The patch must pass the existing scope checks. A Bash denial without a patch fails. With a patch, local mode records `prepared` and publication mode records `blocked`. Neither commits nor publishes.
- The journal test deliberately includes a broken link. It checks that the patch and warning survive reopening the journal, that raw command text stays in the private trace and that the scheduler does not retry the issue. The target repository's tests determine whether the document is valid.

See the [local work guide](operations.md) for manual review steps.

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
