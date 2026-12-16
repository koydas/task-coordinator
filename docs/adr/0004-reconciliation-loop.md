# ADR-0004: Reconcile external work instead of chaining repository workflows

- **Date:** 2026-12-15
- **Status:** Proposed

## Context

ADL executes a defined development pipeline through per-repository GitHub Actions events. Task Coordinator needs to coordinate different operations across multiple repositories and source providers without requiring an installation of its orchestration workflows in every target.

## Decision

Start with a single polling reconciliation loop: discover snapshots, evaluate deterministic rules, identify eligible operations, reserve permitted work, execute through an adapter, record the result and observe again.

All write-capable modes require an explicit central allow-list and configured rules; discovery and preview are read-only and may be broader than execution. Recheck external state and authorization immediately before side effects. Transitions are explicitly configured provider operations, justified by verified results where required. An unavailable source cannot authorize new work based on an unverified stale snapshot. A preview contains explanations, not jobs.

Do not hard-code software development stages or introduce a general-purpose graph engine. Webhooks may later accelerate observation, but must not replace reconciliation or its deduplication.

## Alternatives considered

- Per-repository workflow chaining: reuse of ADL's approach, but creates per-target onboarding and distributed orchestration overhead.
- Generic workflow graph engine: adds machinery before simple rules over external state prove insufficient.

## Consequences

Single-place coordination and easier onboarding; polling adds API load and bounded discovery latency. Rate limiting, partial errors and safe restart behavior must be handled. The first explicit observations and verified label transition are covered by [ADR-0012](0012-operator-recovery.md).
