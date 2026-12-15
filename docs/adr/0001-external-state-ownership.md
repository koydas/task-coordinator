# ADR-0001: External systems own work-item business state

- **Date:** 2026-12-15
- **Status:** Proposed

## Context

GitHub, Azure DevOps and other work-item providers already manage ticket status, tags, ownership and transitions. Mirroring their workflows locally would introduce conflicting sources of truth.

## Decision

Treat external work items as read-only snapshots during rule evaluation. The coordinator owns rule decisions, scheduling and execution attempts, outcomes and audit references. It never owns a duplicate business lifecycle. External mutations must use provider APIs, explicit authorization and a fresh eligibility check. An agent cannot silently advance business state; a configured transition may do so based on an appropriately verified outcome.

## Consequences

Simpler consistency model and vendor independence; execution must handle stale snapshots, API outages and concurrent changes. Status mappings are source-specific configuration/adapter concerns, not domain logic in the core.
