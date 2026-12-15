# Development and testing

## Setup

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
pytest
ruff check .
task-coordinator --version
task-coordinator issues koydas/task-coordinator  # read-only
```

## Repository layout

- `src/task_coordinator/core.py`: pure rule evaluation.
- `src/task_coordinator/cli.py`: read-only GitHub issue listing CLI; no actions executed.
- `tests/test_core.py`: rule-matching tests.
- `.github/workflows/ci.yml`: pytest and Ruff on pushes and PRs.
- `docs/`: product, workflows, architecture, decisions and development instructions.

## Planned integration boundaries

- Provider adapters return normalized work-item snapshots; they do not own rules.
- Rules return action identities; they do not call APIs.
- Execution adapters invoke explicit operations and report results.
- Journal records attempts and outcomes, not external ticket state.

Do not commit tokens, proprietary tickets or customer information. CI configuration exists, but a successful GitHub Actions run has not been verified.

## GitHub adapter limitations

`task-coordinator issues OWNER/REPO` fetches up to 100 open issues from a public GitHub repository and prints normalized JSON. Pull requests are filtered out. Pagination, automatic polling, authentication via CLI and action execution are not implemented. Public API rate limits apply.

## Preview actions without execution

```bash
task-coordinator preview koydas/task-coordinator --rules config/rules.example.json
```

Edit the local JSON rules to match actual GitHub labels. This prints suggested action names for every fetched open issue, including empty suggestions. It does not call agents, mutate issues or persist execution state.

## GitHub-wide simulation update (2026-12-15)

Read [the GitHub-wide simulation guide](simulation.md) for the current implementation: paginated public repository/issue discovery with `task-coordinator preview koydas --all --rules config/rules.example.json`, explanatory rule matches, and a JSON report. Earlier references to a 100-issue limit or lack of pagination describe the previous milestone and are superseded by this update. No agent actions or GitHub writes occur.
