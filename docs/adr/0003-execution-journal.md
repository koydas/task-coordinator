# ADR-0003: Persist execution attempts, not a second workflow

- **Date:** 2026-12-15
- **Status:** Proposed

## Context

Polling, retries and process interruptions can repeat operations or leave external side effects in an unknown state. Auditability requires durable decisions and outcomes without duplicating business state.

## Decision

Use SQLite for the initial single-instance execution journal. Store a stable source/work-item identity, action and policy identity, meaningful input revision or activation identity, target, idempotency key, attempt state, lease, timestamps, error classification and outcome/evidence references.

Reserve eligible work atomically and persist intent before dispatch. Retries reuse the logical operation identity and have a bounded attempt count; later intentional reactivation requires a distinct meaningful revision or explicit rearm, not merely a changed timestamp. Track uncertain outcomes separately from confirmed failures. An expired lease does not establish that a side effect did not happen. Resolve unknown outcomes using adapter reconciliation, or require human intervention when that is unavailable.

There is no claim of exactly-once external execution. Adapters must enforce idempotency or provide reconciliation appropriate to their effects. Store only needed execution metadata and references, redact sensitive data and never persist credentials.

## Consequences

Restart-safe scheduling, auditability and deduplication become possible at the cost of durable state and careful recovery semantics. PostgreSQL or another distributed store is deferred until measured multi-instance requirements justify it. The SQLite journal and bounded leases are implemented for **simulation only**. Simulated leases can expire and retry because no external effect occurs. The real work journal is separate: one initial attempt per issue, persisted intent, pinned revision evidence and unknown-target blocking. [ADR-0012](0012-operator-recovery.md) adds bounded operator rearm and reconciliation. See [iteration 2](../scheduling-simulation.md).
