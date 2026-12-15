# Task Coordinator — Claude instructions

Read `AGENTS.md` and `docs/architecture.md` before changing behavior.

The service discovers external work items, evaluates deterministic business rules, and records decisions and executions. External systems own business state; Task Coordinator owns execution history. Keep connectors behind interfaces. Initial milestone is read-only evaluation; no agent execution or work-item mutation.
