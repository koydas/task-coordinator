# Product overview

## Vision

Task Coordinator is a lightweight, independently deployable service for declarative coordination of work. It discovers work items from multiple repositories and providers, selects eligible actions with deterministic rules, schedules them within capacity and authorization limits, delegates execution, and records outcomes.

The service is intended to make autonomous development easy to adopt across a portfolio without installing its orchestration pipeline in every repository. GitHub is the first integration; Azure DevOps and other work-item sources can be added behind the same core contract.

## Operator experience

The intended daily experience is to create or refine a ticket in its source provider, mark it ready using the configured rule, and let the running coordinator schedule authorized work and delegate it when capacity becomes available. Inspect progress, exceptions and results centrally in a private local operations dashboard instead of launching agents individually. GitHub Issues remains the backlog; GitHub Pages remains the separate public read-only observation surface. See [operating guide](operations.md).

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

Every increment must deliver an observable capability, not just internal infrastructure. Start with the read-only GitHub Pages dashboard of the existing preview, then grow it alongside durable scheduling, controlled CLI execution, the private local operations dashboard and reconciliation. The local dashboard evolves from read-only private visibility toward explicitly supported operator controls. Report only what the implementation can actually prove. See the [iterative roadmap](architecture.md).

## Current status

Public GitHub discovery, paginated read-only previews, a static deployed Pages dashboard, durable single-file SQLite simulated reservations, global/per-target concurrency, attempt limits, deterministic ordering and explanatory outcomes are implemented. Local simulation never invokes an agent or mutates a work item; the separate experimental work CLI polls authorized repositories, delegates scoped implementation to Claude Code (Claude or local Ollama) and optionally creates draft PRs. The [macOS pilot](mac-pilot.md) verified the Claude path through human-approved draft publication.

The [private dashboard](dashboard.md#local-operations) shows attempts and supports opt-in cancellation of queued retries. The [operator CLI](operations.md#operator-recovery) can reconcile specific GitHub outcomes, rearm a bounded local attempt, compare a patch with its base and add one configured verification label after human approval. A [supervised service](operations.md#run-as-a-supervised-service) can run the local session unattended, for local patches only. Broader transitions and automated independent review remain planned. See [simulation](simulation.md), [scheduling simulation](scheduling-simulation.md) and [architecture](architecture.md).
Operators can [forecast a profile](operations.md#forecast-a-workflow) across authorized repositories. Version 1 shows the proposed path and initial eligibility. The regular foreground worker runs independently. A separate [single-issue command](operations.md#prepare-and-check-one-workflow-issue) uses the profile for local preparation and independent verification. Opted-in repositories can also [publish a human-approved draft and observe its checks](operations.md#approve-and-observe-a-workflow-draft).

The [private dashboard](dashboard.md#journal-first-review) puts current journal evidence ahead of saved forecasts. It shows generation budgets and observed progress. Verified patch text requires a separate local opt-in. Execution and approval stay in the CLI.
