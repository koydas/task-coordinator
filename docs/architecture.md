# Architecture

Task Coordinator is a deployable service that queries external systems for eligible work items, applies local business rules, invokes configured operations, and audits outcomes.

## Ownership boundaries

- **External systems (e.g. Azure DevOps):** authoritative work-item lifecycle, status, tags and metadata.
- **Coordinator:** deterministic rule selection, execution attempts, deduplication, retries and audit history.
- **Execution adapters:** provider-specific API or agent invocation, isolated from the rule engine.

## Milestones

1. **Foundation (current):** Python package, pure rule evaluator, tests and CI. No external API calls, database, scheduler or execution yet.
2. **Discovery:** Azure DevOps read-only connector and configuration-driven rules.
3. **Reliability:** SQLite execution journal, idempotency keys, bounded retries and concurrency safeguards.
4. **Execution:** pluggable actions and container deployment; add providers without changing core rules.

Never duplicate the business state machine in the coordinator. The journal tracks attempts, not work-item lifecycle. All external writes require explicit authorization and safe idempotency behavior.

## GitHub first integration (2026-12-15)

The first provider is the user's personal GitHub account (`koydas`), not Azure DevOps. `src/task_coordinator/github.py` implements a read-only repository issue fetch (first page of up to 100 open issues, excluding pull requests); no scheduler, pagination, or execution exists yet. Azure DevOps remains a possible future adapter.

## GitHub-wide simulation update (2026-12-15)

Read [the GitHub-wide simulation guide](simulation.md) for the current implementation: paginated public repository/issue discovery with `task-coordinator preview koydas --all --rules config/rules.example.json`, explanatory rule matches, and a JSON report. Earlier references to a 100-issue limit or lack of pagination describe the previous milestone and are superseded by this update. No agent actions or GitHub writes occur.
