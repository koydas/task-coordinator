# Dashboard — public preview and simulated scheduling

The [dashboard](https://koydas.github.io/task-coordinator/) uses the dark ADL-inspired metric cards and shared portfolio site-kit (version 1.0.0). The first Pages deployment has succeeded. A local renderer consumes a completed public GitHub preview and optionally the matching scheduling simulation report. It never invokes agents or changes GitHub. Task Coordinator has a local site registry entry outside the generated site-kit block until canonical portfolio navigation includes it.

This guide describes the public dashboard and its offline static renderer, not the planned private operations dashboard. The latter reads the local preview and durable journal and may offer validated operator controls only when the underlying service supports them. See [operating guide](operations.md) and [ADR-0007](adr/0007-operational-control-surface.md).

## Private work snapshot

Run `task-coordinator work-dashboard --state-dir "$state"` against the same private journal used for execution. Open the printed `work-dashboard.html` locally. The file is owner-only, has no scripts or remote resources and shows its generation time. Regenerate it after changes. Never copy it into the Pages output.

The attention count includes blocked, failed and uncertain attempts and local patches with Bash warnings. A validation failure identifies the failing step. A successful validation displays base and patch test totals alongside **Awaiting human approval**. The original block remains visible until the operator acts. A draft records the approval in its timeline. An unknown outcome calls for reconciliation.

When publication stops because the default branch advanced, the snapshot calls for `work-refresh`. A failed reapplication appears as a validation failure. After refresh the timeline shows the new base prefix, test totals and pending human approval. The earlier approval remains historical. See [the incident report](mac-pilot.md#incident--main-advanced-after-approval).

The snapshot omits command text, private logs, paths, validation IDs and approval controls. Consult `work-status` for details and use the [CLI recovery procedure](operations.md#recover-a-blocked-draft). GitHub Pages continues to show simulation only.

## How to read it

- **Open issues:** number of discovered and evaluated open issues (PRs excluded).
- **Matching issues:** count with at least one rule match; this is eligibility for planning, not permission to execute.
- **Suggested actions:** number of rule matches, not execution attempts.
- **Repositories with issues:** represented repositories; not the total discovered.
- **Coordination flow:** actual preview counts and simulated reservations, with local real execution not observed by the public build.
- **Scheduling simulation:** reservations acquired in this round, no-op simulated completions, and skipped reasons. The public workflow uses a fresh database each build, not durable production history. No trend, real execution duration, cost, completion rate or quality score is invented.
- **Work items by repository:** compact repository summary sorted by eligible workload, with open and matching counts and a match-rate bar. Expand to read public issue titles, labels, eligibility and applicable rule/action. When no work matches, the rule catalog explains the current required conditions.

The public projection includes public issue IDs, optional issue titles, labels, statuses, configured rule/action names and scheduling decisions. Never publish issue bodies, comments, raw agent outputs or the local journal. Owner-wide public discovery excludes private/unknown visibility repositories. A completed preview accounts for all returned rows, not a globally atomic snapshot of GitHub.

## Build locally

```bash
task-coordinator preview koydas --all --rules config/rules.example.json > preview.json
task-coordinator simulate --report preview.json --db coordinator-sim.sqlite > simulation.json
python -m task_coordinator.dashboard --report preview.json --simulation simulation.json --out _site --as-of "$(date -u '+%Y-%m-%dT%H:%M:%S')"
```

Open `_site/index.html`. Even when local work mode is enabled, this static copy cannot start, pause, approve, retry or cancel work. The simulation input is optional; the renderer checks that its digest and matching decisions correspond to the exact preview. Missing or incomplete reports fail the render rather than display invented evidence. Use public data only for publication.

## GitHub Pages

The [workflow](../.github/workflows/dashboard.yml) runs on main pushes, manual dispatch from main and daily at 11:17 UTC. The build has read permissions only; a separate job publishes the static HTML using Pages permissions. It scans public issues, performs a single simulated scheduling round in a fresh temporary SQLite database, and uploads only the static site. It never uploads the raw journal or preview JSON.

GitHub Pages must use GitHub Actions as its source. Failed scans/builds keep previous deployments; the observation timestamp identifies freshness. This is not a real-time control plane.

Do not edit generated site-kit content manually. Sync its generated Python block using the canonical kit command when the shared navigation changes.
