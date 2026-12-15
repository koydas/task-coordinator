# ADR-0002: Keep rule evaluation deterministic and adapters isolated

- **Date:** 2026-12-15
- **Status:** Proposed

## Context
Work items can come from Azure DevOps, GitHub or other APIs; actions may call agents, scripts or external services. The initial core only matches status and required tags.

## Decision
Use typed, provider-independent inputs and pure Python rule evaluation. Keep discovery and action execution behind adapters. No framework or LLM is required to decide a rule match.

## Consequences
Easy unit testing, repeatability and portability. Adapter-specific capabilities must be normalized explicitly; advanced conditional rules require a deliberate contract extension.
