# ADR-0013 — Configurable workflow forecast

**Status:** Accepted for iteration 5.1

## Context

The operator needs to inspect the same proposed development path across repositories before delegating any new work. Discovery rules, simulation leases and real execution have separate authority.

## Decision

Keep the reference action vocabulary and prerequisite checks in a private planning module outside the deterministic core. Bind named YAML profiles to a subset of the trusted work policy. Apply the existing rule matcher, journal exclusions and batch limits. Forecast only the entry action. Reject execution flags before scanning. Keep the saved projection in the existing private scan file.

## Consequences

There is no workflow cursor, migration, adapter dispatch or new GitHub permission. Historical attempts lack profile-bound evidence and require inspection. A future implementation must establish fresh evidence and approval contracts before using later actions. A generic graph engine and inferred progression from legacy states would introduce unnecessary state and unsafe assumptions.
