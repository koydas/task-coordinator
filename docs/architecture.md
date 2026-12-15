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
