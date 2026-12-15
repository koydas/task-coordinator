# ADR-0001: External systems own work-item business state

- **Date:** 2026-12-15
- **Status:** Proposed

## Context
Azure DevOps (and future providers) already manage ticket statuses, tags, ownership and transitions. Mirroring those workflows locally would introduce conflicting sources of truth.

## Decision
Treat external work items as read-only snapshots during rule evaluation. The coordinator owns only rule decisions, execution attempts, outcomes and audit references. External mutations, if introduced, must use provider APIs and explicit rules.

## Consequences
Simpler consistency model and vendor independence; execution must handle stale snapshots, API outages and concurrent changes.
