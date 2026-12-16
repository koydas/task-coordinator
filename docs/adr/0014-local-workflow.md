# ADR-0014 — Bind local workflow preparation and independent checks

**Status:** Accepted for iteration 5.2

## Context

A forecast cannot authorize dispatch. The trusted pytest runner executes repository code outside the worker sandbox. An operator needs to inspect a retained patch before running it.

## Decision

Keep the forecast read-only. Require a separate explicit single-issue preparation under the existing session lock. Check configured Markdown sections and labels on the live issue before allocating a generation. Bind the selected profile, work policy and input digest to the reservation. Use the existing sandbox and local-only worker. Keep the existing retry budget and recheck specification and bindings on explicit retries.

Require the profile again for independent checks. Pin the same inputs and remote base before and after testing. Use a distinct successful event that grants neither publication nor label authority. Keep review and publication for future iterations.

## Consequences

A structural check cannot judge the quality of a specification. Failed admission consumes no generation. Interrupted local work follows the existing conservative recovery rules. A saved forecast is historical. The private journal records execution evidence without a second business-state cursor.
