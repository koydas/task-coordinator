# Dashboard — public preview

The first observable iteration renders a completed public GitHub issue preview as static HTML using Python's standard library. It cannot trigger actions, modify work items or display live agent state.

## Layout

The visual language follows ADL: compact dark metric cards, a coordination flow, a quality/reliability summary and detailed drill-downs. It uses the shared portfolio site-kit (version 1.0.0). Task Coordinator is registered locally outside the generated block until the canonical portfolio navigation includes it. Do not edit generated site-kit contents by hand; sync using the canonical kit's `sync --python` command.

| Indicator | Meaning |
| --- | --- |
| Open issues | Discovered open issues evaluated by rules; PRs excluded |
| Matching issues | Issue count with at least one matching rule |
| Suggested actions | Rule-match count, not the number of executed operations |
| Repositories with issues | Distinct repositories represented in rows, not total discovered repositories |

The flow shows discovery, rule evaluation and suggestions. Execution remains explicitly disabled, rather than showing a misleading zero. No invented trends, costs, approvals, test gates or runtime metrics are displayed. A complete preview accounts for all returned rows, not a globally atomic snapshot; GitHub issues may change during discovery.

## Build locally

```bash
task-coordinator preview koydas --all --rules config/rules.example.json > preview.json
python -m task_coordinator.dashboard --report preview.json --out _site --as-of "$(date -u '+%Y-%m-%dT%H:%M:%S')"
```

Open `_site/index.html`. The renderer makes no network requests; it can also render a completed offline fixture. Invalid counts, duplicate IDs and inconsistent matches fail the build.

## GitHub Pages

The [dashboard workflow](../.github/workflows/dashboard.yml) runs on main pushes, manual dispatch from main and a daily 11:17 UTC schedule (a chosen initial cadence, not a real-time SLA). It uses the checked-in example rules; edit them through an ordinary reviewed repository change to adjust publicly visible simulation behavior. Scan and build require read permissions only. The separate deployment job holds the Pages publishing permission. No raw preview artifact is published: the HTML contains public issue references, labels, rule/action names and explanations only.

Enable **Settings → Pages → Build and deployment → Source: GitHub Actions**, then run the workflow if needed. The target URL is https://koydas.github.io/task-coordinator/. A failed discovery/build does not deploy a falsely complete snapshot; the prior successful deployment remains and its observation time tells readers how old it is. The first deployment has not been verified.

Never use a private or arbitrary local preview for public publication. Owner-wide discovery requires explicit public visibility. Future journal-based reports need a deliberately redacted public projection, not raw execution records.

Subsequent increments extend this dashboard only when their underlying capabilities provide evidence: simulated WIP and reservations, real attempts and outcomes, verified external transitions, and finally measured reference-workflow behavior.
