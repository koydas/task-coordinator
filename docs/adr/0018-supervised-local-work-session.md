# ADR-0018 — Supervised local work session

**Status:** Accepted (experimental). Rendering and command contracts are tested offline; a live launchd or systemd run has not been observed yet.

## Context

The operator wants Task Coordinator to work on its own once configured, using Claude Code and the GitHub CLI installed on the host. `work --execute` already polls, but it runs in a foreground terminal and ends after `max_tickets` attempts. [ADR-0008](0008-local-work-mode.md) keeps execution explicit and bounded, [ADR-0012](0012-operator-recovery.md) reserves recovery, verification and approval for the operator, and the architecture requires that a restart does not silently enable real execution.

A container was tried first and abandoned. On a Colima (Ubuntu 24.04) VM, Claude Code's Linux sandbox (bubblewrap) failed until the VM kernel setting `kernel.apparmor_restrict_unprivileged_userns` was set to 0, and then needed both `seccomp=unconfined` and `apparmor=unconfined`. The pilots used the macOS sandbox, so a container would also have been a new, unverified isolation surface, with a VM to maintain.

## Decision

- **Supervise the existing session, do not add a daemon mode.** A launchd job (macOS) or `systemd --user` unit (Linux) runs `task-coordinator work --execute` with the operator's private policy. The core, the dispatcher and the sandbox are unchanged.
- **Local patches only.** The definition never contains `--publish`. The session prepares patches. Verification, approval, labels and publication stay with the operator ([ADR-0012](0012-operator-recovery.md), [ADR-0014](0014-local-workflow.md), [ADR-0015](0015-workflow-drafts.md)). `service` commands are operator-only and listed in the worker's reserved commands.
- **Install is not start.** `service install` validates the policy and engine, requires `claude`, `gh` and `git` on the host, and writes a definition. `service start` is a separate action. On macOS the definition lives in the state directory, outside `~/Library/LaunchAgents`, so no login loads it. The systemd unit has no `[Install]` section, so it cannot be enabled. A reboot never resumes execution.
- **Drain on SIGTERM.** The session sets a stop flag: the running attempt finishes and is recorded, no new one starts, and an idle poll wakes at once. The supervisor's stop timeout is the policy's `timeout_seconds` plus five minutes. systemd uses `KillMode=mixed` so only the coordinator receives SIGTERM, not the agent.
- **Restart failures, not completion.** launchd `KeepAlive` with `SuccessfulExit: false` and systemd `Restart=on-failure`, five minutes apart. A session that spent its ticket budget exits successfully and stays stopped, so `max_tickets` remains a bound per `start`, not a global rate.

## Alternatives rejected

- **A container.** Measured above: it needs relaxed seccomp and AppArmor and a VM kernel change, on a sandbox implementation the pilots did not exercise.
- **Start at login or boot.** It would make a restart enable real execution without an operator decision.
- **An in-process daemon mode with no budget.** It would remove the per-session bound that `max_tickets` provides and add a long-lived process to the trusted code.
- **Publishing from the service.** The direct draft path carries no independent test evidence and would make the service the last gate before a public PR.
- **Killing the agent on SIGTERM.** Simpler, but it ends every stop as `unknown` and blocks the repository until manual reconciliation.

## Consequences

- A kill, crash or power loss during an attempt still leaves it `unknown`, blocking that repository until `work-reconcile`. Drain narrows the window; it does not remove it.
- The supervised session uses the legacy `work` path. It does not enforce the required specification sections of [ADR-0014](0014-local-workflow.md), which only `work-prepare` checks.
- On macOS the job needs the user's logged-in session to read Keychain credentials. A Linux user unit ends at logout unless the operator enables lingering.
- Windows is unsupported, as for every real work session.
- Real behavior of `launchctl bootstrap` and `bootout`, restart throttling and the stop timeout is unobserved. The first live runs belong in the [pilot report](../mac-pilot.md).
