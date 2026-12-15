# task-coordinator

**Provider-independent, rule-driven coordination of work items and agent operations.**

Task Coordinator is a lightweight, declarative orchestration service intended to discover work across repositories and work-item providers, determine eligible actions, schedule them within explicit limits, delegate execution to interchangeable adapters, and retain an audit trail. External systems remain the source of truth for work-item business state.

Software development is a reference use case, not a built-in pipeline. The lessons from [Autonomous Dev Loop](https://github.com/koydas/autonomous-dev-loop) inform the reliability boundaries, but ADL is neither a dependency nor a feature-parity target.

> **Current status: read-only foundation.** GitHub-wide paginated discovery, deterministic status/tag matching, explanatory JSON previews, a static dashboard renderer and Pages publishing workflow, unit tests and CI are implemented. The first Pages deployment is not yet verified. Persistent execution state, scheduling, action execution, external mutations, and container deployment are planned, not operational.

## Development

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

The preview performs read-only discovery and rule matching. It never starts an agent or changes GitHub. Set `GITHUB_TOKEN` optionally for authenticated requests.

## Dashboard

The [GitHub Pages dashboard](https://koydas.github.io/task-coordinator/) is intended to publish the latest complete public GitHub preview. It shows discovered issues, matching rules and suggested actions, not executions. The first deployment requires GitHub Pages to be enabled with GitHub Actions as its source.

See [dashboard guide](docs/dashboard.md) for offline rendering and publication.

## Design constraints

- One coordinator can serve multiple explicitly authorized repositories and work-item providers; no coordinator workflow installation in every target repository.
- Keep decision-making deterministic. Agents, scripts and APIs execute actions through adapters, outside the core.
- Store execution state and audit history, not a duplicate work-item lifecycle.
- Require explicit execution authorization, bounded attempts, isolation and reliable recovery before enabling side effects.
- Prefer a single Python process and SQLite initially. Add infrastructure only when measured needs justify it.

## Documentation

- [Product overview](docs/overview.md): vision, scope and non-goals.
- [Architecture](docs/architecture.md): boundaries, implementation status and roadmap.
- [Workflows](docs/workflows.md): reconciliation and a configurable software-delivery example.
- [Rule semantics](docs/rules.md): implemented matching and current JSON configuration.
- [GitHub provider](docs/github-provider.md): read-only discovery and limits.
- [Dashboard](docs/dashboard.md): public read-only snapshots, visual design and publication.
- [GitHub-wide simulation](docs/simulation.md): current commands and report.
- [Development guide](docs/development.md): setup and extension boundaries.
- [Skills and execution boundaries](docs/skills.md): proposed portable instructions and enforced scope.
- [Architecture decisions](docs/adr/README.md): design and trade-offs.
