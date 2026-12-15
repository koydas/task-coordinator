# ADR-0002: Keep rule evaluation deterministic and adapters isolated

- **Date:** 2026-12-15
- **Status:** Proposed

## Context

Work items can come from GitHub, Azure DevOps or other APIs; actions may call agents, scripts, CI or external services. The initial core only matches status and required tags.

## Decision

Use typed, provider-independent inputs and pure Python rule evaluation. Keep discovery, execution and external transitions behind adapters. No framework or LLM is required to decide eligibility. The core has no built-in coding, PR review, generation, fix or documentation workflow. Workflows emerge from rules over external state and verified action outcomes.

ADL is a reference use case and source of reliability lessons, not a dependency or feature-parity requirement.

## Consequences

Easy unit testing, repeatability and portability. Adapter-specific capabilities and advanced conditions require deliberate contracts. Avoid building a generic workflow DSL or duplicating agents' internal capabilities.
