# ADR-0015 — Human-approved workflow drafts and observations

**Status:** Accepted for iteration 5.3

## Context

ADR-0014 established local verification only. The issue 30 pilot showed that passing checks can coexist with editorial concerns. Neither its evidence nor an action name is publication authority.

## Decision

Require an exact target opt-in, the publish-draft action and an explicit operator approval of the latest draft-specific check. Use the existing validation, refresh, metadata and create-only publication adapters. Record approval before remote effects. Recheck GitHub and confirm the resulting draft against the approved commit. Uncertainty blocks the repository until explicit reconciliation. An operator can observe the recorded PR and checks at its current head without updating GitHub.

## Consequences

Old checks remain local. Existing direct publication and blocked-draft recovery retain their contracts. Observations are timestamped audit evidence and confer no acceptance, retry or merge authority. No polling service or schema migration is required.
