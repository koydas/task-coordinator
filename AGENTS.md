# Agent instructions

## Documentation sync (required)
Before completing a change, inspect the final diff and update affected README, docs, configuration examples, and operational instructions in the same change. Report documentation impact explicitly.

## Engineering constraints
- Keep Azure DevOps authoritative for work-item business state.
- Persist only coordinator execution state and audit history locally.
- Never execute an external action without an explicit configured rule.
- Prefer deterministic rules, testable adapters, and idempotent execution.
- Do not commit credentials or proprietary work-item data.
