# Product overview

## Vision

Task Coordinator is a lightweight, independently deployable service for declarative coordination of work. It discovers work items from multiple repositories and providers, selects eligible actions with deterministic rules, schedules them within capacity and authorization limits, delegates execution, and records outcomes.

The service is intended to make autonomous development easy to adopt across a portfolio without installing its orchestration pipeline in every repository. GitHub is the first integration; Azure DevOps and other work-item sources can be added behind the same core contract.

## Responsibilities

- Discover and normalize external work-item snapshots.
- Evaluate user-defined rules and explain eligibility.
- Schedule authorized work according to global and target-specific capacity.
- Delegate to agents, scripts, CI or APIs through interchangeable action adapters.
- Record execution attempts, failures, results and references; reconcile external state.

## Scope and non-goals

The coordinator does not own a fixed development workflow, generate code, review code itself, implement LLM providers or manage prompt context. It does not replace the ticket provider, introduce a second business state machine, or aim to be a general-purpose workflow engine. Domain-specific behavior belongs in configuration and adapters.

[Autonomous Dev Loop](https://github.com/koydas/autonomous-dev-loop) is a reference use case and source of reliability lessons, not a dependency or migration specification. A typical software delivery process (specification validation, implementation, independent review, bounded correction and human acceptance) is one composition of actions, not a built-in lifecycle. Non-code operations such as documentation audits or consistency checks can use the same core.

Success means obtaining useful, verifiable outcomes with less operational and implementation complexity, not reproducing ADL's feature set.

## Iterative delivery

Every increment must deliver an observable capability, not just internal infrastructure. Start with the read-only GitHub Pages dashboard of the existing preview, then grow it alongside durable scheduling, controlled execution and reconciliation. Report only what the implementation can actually prove. See the [iterative roadmap](architecture.md).

## Current status

Public GitHub discovery, paginated read-only previews, a static deployed Pages dashboard, durable single-file SQLite simulated reservations, global/per-target concurrency, attempt limits, deterministic ordering and explanatory outcomes are implemented. Local simulation never invokes an agent or mutates a work item; real execution, automatic reconciliation/polling, external transitions and container deployment remain planned. See [simulation](simulation.md), [scheduling simulation](scheduling-simulation.md) and [architecture](architecture.md).