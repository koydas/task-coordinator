# Agent instructions

## Documentation sync (required)
Before completing a change, inspect the final diff and update affected README, docs, configuration examples, and operational instructions in the same change. Report documentation impact explicitly.

## Engineering constraints
- Keep external work-item providers (GitHub, Azure DevOps, others) authoritative for business state.
- Keep the core deterministic, provider-independent and free of domain-specific workflows or LLM calls.
- Persist only coordinator execution state and audit history locally.
- Never execute an external action without an explicit configured rule and authorization. Discovery does not imply execution permission.
- Prefer testable, isolated adapters and idempotent/reconcilable execution; do not blindly retry uncertain side effects.
- Prefer minimal single-instance architecture until measured requirements justify more.
- Do not commit credentials or proprietary work-item data.
