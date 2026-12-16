# ADR-0006: Centralize scheduling and concurrency

- **Date:** 2026-12-15
- **Status:** Proposed

## Context

Multiple repositories compete for execution capacity. Independent repository pipelines cannot enforce a common WIP budget or consistently arbitrate conflicting operations without additional coordination.

## Decision

Use a single-instance scheduler with a global concurrency limit and configurable limits per execution target (for repository work, the repository). Prefer deterministic ordering by configured priority with a stable tie-break, and expose why an eligible action was not scheduled. Do not implicitly grant priority from untrusted ticket content.

Reserve attempts atomically in the journal before dispatch. For the initial implementation, allow at most one active mutating operation for a work item and do not dispatch conflicting matching rules until precedence is explicitly configured. Revalidate authorization, eligibility and target capacity when taking a reservation. Expired leases require reconciliation for side-effecting work.

Keep retry limits and timeouts explicit. Distinguish eligible, reserved, running, awaiting reconciliation, succeeded and terminal failure in execution state; these are not external ticket statuses.

The configuration may define shared rules across sources and target-specific overrides with validated precedence. Reject ambiguous configuration instead of guessing. Discovery scope does not imply authorization to execute.

## Alternatives considered

- Rely on per-repository workflow concurrency: cannot express global capacity.
- Distributed queue and worker fleet: unnecessary initial operational overhead; revisit with evidence of scale requirements.

## Consequences

Central visibility into waiting work, capacity and failures, with an initial single-instance availability trade-off. A scheduler must not let an unhealthy target block unrelated targets indefinitely. The deterministic initial scheduler and SQLite capacity/reservation constraints are implemented for local simulation only; the separate [foreground worker](0008-local-work-mode.md) dispatches bounded batches. [Explicit retries](0012-operator-recovery.md) run one at a time under the session lock. General priority configuration remains pending. See [iteration 2](../scheduling-simulation.md).
