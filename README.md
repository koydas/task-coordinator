# task-coordinator

**Provider-independent, rule-driven coordination of work items and agent operations.**

Task Coordinator is intended to discover eligible work items from systems such as Azure DevOps, evaluate deterministic rules, delegate operations to pluggable tools, and retain an execution audit trail. External systems remain the source of truth for work-item business state.

> **Status: foundation only.** The repository currently contains a pure rule evaluator, CLI placeholder, unit tests, and CI. GitHub issue discovery (first page, read-only) is implemented, but persistence, scheduling, agent execution, and Docker deployment are **not implemented yet**.

## Development

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
pytest
ruff check .
task-coordinator --version
task-coordinator issues koydas/task-coordinator  # read-only; first 100 open issues
task-coordinator preview koydas/task-coordinator --rules config/rules.example.json  # suggested actions only
```

## Structure

- `src/task_coordinator/`: provider-independent domain logic and CLI.
- `tests/`: deterministic unit tests.
- `docs/architecture.md`: boundaries and phased roadmap.
- `AGENTS.md`, `CLAUDE.md`, `.claude/`: AI-assisted engineering conventions.
- `.github/workflows/ci.yml`: automated checks.

## Design constraints

- Business state belongs to the external work-item provider.
- The coordinator will persist its own execution and audit records, not a duplicate work-item workflow.
- Actions require explicit rules; retries and concurrency controls must be designed before external side effects.
- Public repository: never commit private work-item data or credentials.

See [architecture](docs/architecture.md).

## Documentation

- [Product overview](docs/overview.md): scope, responsibilities and implementation status.
- [Architecture](docs/architecture.md): boundaries and milestones.
- [Workflows and Mermaid diagram](docs/workflows.md): intended flow and implemented matching semantics.
- [Development guide](docs/development.md): setup, tests and extension points.
- [Architecture decisions](docs/adr/README.md): proposed decisions and trade-offs.

- [GitHub provider](docs/github-provider.md): API, mapping, limits and sequence diagram.
- [Rule semantics](docs/rules.md): JSON configuration, matching behavior, examples and limitations.

## GitHub-wide simulation update (2026-12-15)

Read [the GitHub-wide simulation guide](docs/simulation.md) for the current implementation: paginated public repository/issue discovery with `task-coordinator preview koydas --all --rules config/rules.example.json`, explanatory rule matches, and a JSON report. Earlier references to a 100-issue limit or lack of pagination describe the previous milestone and are superseded by this update. No agent actions or GitHub writes occur.
