# ADR-0016 — Journal-first private dashboard

**Status:** Accepted for iteration 5.3.1

## Context

A saved forecast can predate a targeted run. The 5.2 pilot showed the same issue waiting and verified. Operators also need quick access to the exact evidence behind a check.

## Decision

Show attempts first, prioritizing current alerts and approval requests. Exclude attempted issues from the saved forecast without changing the file. Show configured limits separately from journal counts. Never infer live session consumption from unrelated attempts. Summarize the newest workflow generation per issue in one progress table built from the same milestones as its card.

Keep patch text out of default responses, static snapshots and Pages. Allow an explicit loopback-only option for small verified UTF-8 patches at fixed locations. Compare the SHA-256 digest before rendering escaped text. No arbitrary file endpoint or new execution control is needed.

## Consequences

Anyone with access to that private session can read embedded patches even when collapsed. The operator still reviews the original artifact and authorizes actions separately. A saved forecast cannot tell whether unattempted issues remain eligible.
