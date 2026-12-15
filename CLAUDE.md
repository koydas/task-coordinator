# Task Coordinator — Claude instructions

Read `AGENTS.md` and `docs/architecture.md` before changing behavior.

The service discovers external work items, evaluates deterministic rules, schedules authorized operations, delegates execution to adapters, and records outcomes. External systems own business state; Task Coordinator owns execution state. Keep providers and actions behind interfaces; do not embed a development workflow or LLM implementation in the core. Current implementation includes read-only discovery, rule preview, local simulated scheduling and public dashboard; real execution and mutations remain planned.
