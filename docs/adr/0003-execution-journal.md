# ADR-0003: Persist execution attempts, not a second workflow

- **Date:** 2026-12-15
- **Status:** Proposed

## Context
Polling and retries can trigger the same operation repeatedly. Auditability requires durable decisions and outcomes without duplicating ticket lifecycle state.

## Decision
Introduce a small execution journal in a future milestone: work-item reference, rule/action identity, idempotency key, attempt status, timestamps, errors and outcome references. SQLite is a candidate for a single instance; PostgreSQL is a candidate when multi-instance coordination becomes necessary. Neither is implemented yet.

## Consequences
Reliable retries and traceability become possible, at the cost of storage and concurrency management. Idempotency must also be respected by side-effecting adapters.
