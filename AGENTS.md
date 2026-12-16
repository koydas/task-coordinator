# Agent instructions

## Documentation sync (required)
For every iteration, perform this review without waiting for a reminder. Do it before committing, opening or updating a PR, or handing off uncommitted changes.

1. Compare the complete branch diff against its base, including pending changes. Check implemented commands, defaults, permissions, state transitions and failure paths against the README, overview, architecture, workflows, provider and dashboard guides, rules, configuration examples, operations and development guides.
2. Review Mermaid diagrams, ADRs and their index, CLAUDE.md, docs/skills.md and packaged SKILL.md files. Preserve decision history and distinguish shipped behavior from future plans. Update affected material in the same change.
3. Run `pytest -q tests/test_documentation.py` and extend coverage for new contracts. Parse changed Mermaid diagrams and check their meaning against the implementation. Passing tests alone cannot establish that a diagram or guide is current.
4. Inspect the final diff again. Report documentation changes, verification results and any gaps in the handoff.

## Engineering constraints
- Keep external work-item providers (GitHub, Azure DevOps, others) authoritative for business state.
- Keep the core deterministic, provider-independent and free of domain-specific workflows or LLM calls.
- Persist only coordinator execution state and audit history locally.
- Never execute an external action without an explicit configured rule and authorization. Discovery does not imply execution permission.
- Prefer testable, isolated adapters and idempotent/reconcilable execution; do not blindly retry uncertain side effects.
- Prefer minimal single-instance architecture until measured requirements justify more.
- Do not commit credentials or proprietary work-item data.
