# Private operations and public reporting

The [dashboard](https://koydas.github.io/task-coordinator/) uses the dark ADL-inspired metric cards and shared portfolio site-kit (version 1.0.0). The first Pages deployment has succeeded. A local renderer consumes a completed public GitHub preview and optionally the matching scheduling simulation report. It never invokes agents or changes GitHub. Task Coordinator has a local site registry entry outside the generated site-kit block until canonical portfolio navigation includes it.

## Local operations

Use the same private state directory for preview, worker and dashboard. The default is `~/.local/state/task-coordinator/work`. Supply `--state-dir` to each command if using another directory.

```sh
# Optional authenticated GitHub scan using the local work policy
task-coordinator work --save-preview
# Requires an existing work journal. No GitHub access needed to serve.
task-coordinator work-dashboard --serve
```

Open the private URL printed in the terminal. Keep it secret, including browser history. Each launch uses a new random path and port on 127.0.0.1. Stop with Ctrl+C. Use **Refresh** to reread local files and expand **Attempt details** for timing, outcome, artifact availability and validation history. Use `work-status` for full evidence. No agents run and no external actions can be approved here.

The default server remains read-only. Start `task-coordinator work-dashboard --serve --allow-cancel` to enable the **Cancel queued retry** button for pending local retries. Anyone with local access to this private URL can use this control. The server requires the exact local host, same origin, a private form path and a POST. A stale form returns HTTP 409 after claim or cancellation. Refresh to see the audit event. A queued retry appears in attempt history, outside the unattempted discovery count. Approval and execution stay in the [CLI](operations.md#operator-recovery).

The ordinary work scan atomically replaces owner-only `work-preview.json` after successful discovery. It records eligible issue references, label, scan time and batch limits. Repeat the preview with the same config and engine as the worker to update it. A failed scan leaves the previous timestamp intact. Refresh alone never rescans GitHub. Without a scan the queue and limits are unavailable.

The queue excludes attempted issues and estimates a fresh batch using recorded running attempts, uncertain repositories, one slot per repository and saved limits. A running record can outlive a worker. The view cannot infer liveness, the remaining session budget or changes since discovery.

Append `--simulation-db /path/to/simulation.sqlite` to the serve command to inspect a separate simulation journal. Expired reservations remain unchanged until the simulator recovers them. Missing or unreadable requested journals do not trigger database creation. Never publish the private directory or forward the port.

### Older work journals

Serving a journal containing only `work_attempts` previously returned HTTP 503 because the reader queried the missing `work_reviews` table. The dashboard now displays attempts without review events and leaves the schema unchanged. Verify with `pytest -q tests/test_local_dashboard.py -k legacy` or serve the older journal and check that Refresh returns HTTP 200.

## Private work snapshot

Run `task-coordinator work-dashboard --state-dir "$state"` against the same private journal used for execution. Open the printed `work-dashboard.html` locally. The file is owner-only, has no scripts or remote resources and shows its generation time. Regenerate it after changes. Never copy it into the Pages output.

For new attempts, **Independent Markdown check** shows the number of relative links checked and broken. An incomplete or failed check requires attention even if the patch is prepared. A Bash warning remains visible independently. Older attempts have no check counts. Restart a running dashboard after upgrading the renderer.

The attention count includes blocked, failed and uncertain attempts and local patches with Bash warnings. A validation failure identifies the failing step. A successful blocked-draft validation displays base and patch test totals alongside **Awaiting human approval**. A local check instead displays **Local patch independently checked**. The journal keeps the state `prepared` until the operator authorizes a label write. **Verified label observed** means GitHub confirmed the label. It says nothing about merge or issue closure. The original block remains visible until the operator acts. A draft records the approval in its timeline. An unknown outcome calls for reconciliation.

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

## Workflow forecast

A [saved workflow scan](operations.md#forecast-a-workflow) replaces the ordinary queue estimate in the private loopback view. Each unattempted issue shows its repository, profile, planned path and either its next action or exclusion reason. The timestamp and limits belong to the saved scan. Refresh rereads the file and journal independently. Run another scan after policy, journal or GitHub changes. Saving a regular preview restores the ordinary queue. The static work snapshot and Pages do not consume workflow forecasts.

## Local workflow evidence

Both private views show specification checks, profile name, required sections and the retained attempt. Expand Attempt details on loopback. Prepared candidates prompt the operator to inspect the patch before checking. A successful workflow check shows the candidate tree prefix and base / patch test counts. The result applies at check time. A failed or interrupted check requires inspection. Admission failures before reservation appear only in the CLI. The saved forecast remains a separate point-in-time estimate. Neither view can launch preparation or verification.

## Workflow drafts

The private views identify a draft awaiting operator approval and retain independent counts in the timeline. After confirmation they link to the repository PR. Use [work-observe](operations.md#approve-and-observe-a-workflow-draft) to record a timestamped snapshot of draft, ready, closed or merged state, head prefix and check-run totals. A changed head carries a warning. The publication event records history even when the PR later closes. Browser refresh alone does not contact GitHub. Neither private view approves publication. Pages receives no PR journal data.

## Journal-first review

The private views count repositories represented in the journal, recorded running attempts, queued retries and current attempts needing attention. Approval requests count toward attention. Current alerts appear first, then other current attempts, then superseded history. Within each group, newer attempt IDs appear first. The issue budget counts all generations, including cancellations, against the three-attempt cap. This is distinct from the saved session ticket limit. The journal does not establish worker liveness or remaining session budget.

Workflow cards show specification, implementation and verification milestones. A check mark represents journal evidence for that attempt. A hollow circle means the step lacks current confirmation. The draft step appears after draft-specific validation. PR state and head changes are separate observations.

Above the cards, **Workflow progress** lists the newest workflow generation of each issue with the same milestones and its current status. Rows needing a decision come first. A dash means the issue has no draft step. Superseded generations and non-workflow attempts are omitted. On narrow screens each issue becomes a stacked row. The table repeats card evidence only and offers no controls. The loopback page places saved limits in the header and collapses unattempted work and simulation below the cards.

### Optional patch preview

```sh
.venv/bin/task-coordinator work-dashboard --state-dir "$state" --serve --show-patches
```

Use only on a trusted local machine. Anyone with the private URL can read the patch text in the HTML, even with the disclosure closed. Never share that URL. Stop the server with Ctrl+C when done. The default server, static snapshot and public Pages exclude patch text.

Expand **View verified patch** for the latest eligible successful check. The server accepts a regular UTF-8 changes.patch of at most 128 KiB from the attempt or refreshed validation directory. It rejects symbolic links (the file is opened without following links) and mismatched SHA-256 digests. Malformed or older evidence in the journal also shows the unavailable notice and never prevents the rest of the page from rendering. An unavailable preview is not a failed check. Inspect the original artifact via work-status. This view cannot authorize publication.
