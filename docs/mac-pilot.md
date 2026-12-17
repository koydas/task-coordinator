# macOS pilot — from GitHub issue to local patch

On 2026-12-15 (Montreal), the third run produced a documentation patch that passed **157 target documentation tests**. The second run also produced a patch, but one test found a broken link. Both attempts ended in `prepared`. That state tells the operator a scoped patch is available for inspection. It says nothing about the test result.

## Iteration 4 follow-up on 2026-12-16

The [issue #31 pilot](https://github.com/koydas/repo-orchestrator/issues/31) exercised [operator recovery](operations.md#operator-recovery) in the same journal. Rearming attempt 3 created attempt 4. Explicit local execution prepared one guide with seven valid links and no Bash denials. The worker passed 134 primary documentation tests. Three additional tests failed because the disposable environment lacked the project CLI and optional investigation dependencies.

The independent environment passed 155 tests on the base and 157 on the candidate across all three documentation suites. Adding the label rule changed the policy binding, so the operator repeated the check before approving `patch-verified`. GitHub confirmed both the existing readiness label and the new label on the open issue. The patch stayed local. Cancellation and uncertain responses were tested with fixtures.

## What stayed fixed

The following sections describe the original issue #13 pilot.

- [Task Coordinator PR #5](https://github.com/koydas/task-coordinator/pull/5) ran on Apple Silicon with Claude Code 2.1.345, an authenticated Claude subscription and the default model selection.
- [repo-orchestrator #13](https://github.com/koydas/repo-orchestrator/issues/13) requested a design for the historical D2 discrepancy. The worker could edit documentation only. No implementation or changes to the repositories discussed in the design were requested.
- All three intent records had the same ticket input digest and [target base revision](https://github.com/koydas/repo-orchestrator/tree/6913c19166cb7180ec72f2bfb01d36ac61640e6b). The preview returned only #13 with the `ai-ready` label. The policy allowed only `docs/` in that repository, with protected paths still excluded, one worker, one ticket and a 900-second timeout.
- Each run used `work --engine claude --execute --once` with publication disabled. The operator explicitly requested the repeat experiments. They used separate private journals after confirming the previous local-only outcome. The original records were preserved. A new journal does not know about previous attempts. Never switch journals to retry an uncertain external effect.

## Three live attempts

| Attempt | Coordinator revision | Elapsed | Claude result | Journal and artifact |
| --- | --- | --- | --- | --- |
| 1 | `b4d2f51` | 2m 54s | Success, one Bash denial during file discovery | `failed`. The adapter rejected the result before checking the diff. No coordinator patch. |
| 2 | Local fix later committed as `1d73503` | 2m 36s | Success, one Bash denial while preparing a link check | `prepared` with a warning. Two documentation files. Independent check failed. |
| 3 | `67acfac` | 2m 59s | Success, no permission denials | `prepared`. Three documentation files, 85 insertions and one deletion. Independent checks passed. |

Elapsed time comes from each journal's start and finish timestamps. Replaying the first trace against the fix was a separate offline check. It did not rerun Claude or change the failed record.

The [adapter regression tests](development.md#regression-test-for-denied-bash-commands) cover the original failure. A successful result with only Bash denials now goes through patch validation. A valid patch stays local even if publication was requested. See [ADR-0008](adr/0008-local-work-mode.md) for the boundary.

## Independent verification

The worker lacked pytest in its sandbox. The operator tested clean copies of the base and each retained patch outside the worker with the same Python 3.13 environment and the target's development and investigation dependencies. The first comparison with incomplete dependencies had three failures on the unchanged base too. Those failures disappeared with the complete dependencies.

| Target snapshot | Passed | Failed | Observation |
| --- | ---: | ---: | --- |
| Unchanged base | 155 | 0 | Reference run |
| Base plus attempt 2 | 156 | 1 | A quoted README link pointed to a missing file |
| Base plus attempt 3 | 157 | 0 | The plan and its references passed the selected suites |

The extra cases come from documentation tests parametrized over Markdown files. In attempt 2, `test_relative_links_and_anchors_resolve` resolved `docs/adr/README.md` relative to the new plan in `docs/m4/`. Quoting Markdown does not disable its links. The final plan used a source locator in code formatting. It also updated `docs/mvp.md` and `docs/workflows.md`.

### Repeat the comparison without calling Claude

Use only reviewed, trusted inputs. Start in a local repo-orchestrator clone containing the recorded commit. Set `PATCH` to the absolute path of a retained private patch. The following example uses a fresh directory for each comparison. Install dependencies from the trusted base only. The candidate uses its own source tree through `PYTHONPATH`.

```bash
set -eu
: "${PATCH:?Set PATCH to an absolute path to changes.patch}"
base=6913c19166cb7180ec72f2bfb01d36ac61640e6b
check=$(mktemp -d)
mkdir "$check/base" "$check/candidate"
git archive "$base" > "$check/base.tar"
tar -xf "$check/base.tar" -C "$check/base"
tar -xf "$check/base.tar" -C "$check/candidate"
python3.13 -m venv "$check/venv"
python="$check/venv/bin/python"
(cd "$check/base" && "$python" -m pip install -e '.[dev,investigation]')
(cd "$check/candidate" && git apply --check "$PATCH" && git apply "$PATCH")
for tree in base candidate; do
  echo "Testing $tree"
  (cd "$check/$tree" && PYTHONPATH=src "$python" -B -m pytest -p no:cacheprovider -o addopts= -q \
    tests/test_docs.py tests/test_docs_m2.py tests/test_docs_m3.py)
done
```

If the base fails, resolve the environment or baseline discrepancy before attributing failures to a patch. Keep temporary copies private. For a new live session, follow the [operating guide](operations.md#first-session-on-macos) and review the exact preview before execution.

## Limits of the initial local pilot

The [coordinator CI run](https://github.com/koydas/task-coordinator/actions/runs/49688009122) at `67acfac` passed 39 tests and Ruff. It checked the packaged prompt and adapter behavior offline. It did not run the live pilot or the target's documentation tests.

This was a design ticket. It did not exercise a worker writing a failing test before a code fix. The passing checks do not establish the correctness of every design assumption, including the proposed change in finding attribution. Human review remains open. The pilot did not test Ollama, live draft publication, concurrent repositories or the full sandbox isolation boundary. No automatic independent verification gate was added.

## Blocked publication follow-up

A subsequent run on the same base explicitly requested a draft. Claude reported success with two Bash denials during fixture discovery and environment inspection. The adapter retained a two-file patch with 101 additions and stopped before commit or push. The operator independently passed 155 base and 157 candidate tests, but the original CLI could not attach that evidence to the blocked attempt.

The [recovery procedure](operations.md#recover-a-blocked-draft) was then tested against that original journal. It exported the pinned trees, ran the same three suites again and recorded 155 and 157 passing cases. The private dashboard showed the denial, one attempt requiring attention and a pending decision. No second Claude run, remote branch or draft was needed to validate the patch. The approval path was exercised separately with a local Git commit and simulated GitHub calls. The subsequent live attempt encountered a moved base, described below.

## Incident — main advanced after approval

### Symptom and reproduction

On the publication attempt for [repo-orchestrator #13](https://github.com/koydas/repo-orchestrator/issues/13), the operator approved the validated patch. The CLI stopped with `Default branch moved; patch retained`. The private journal showed an approval followed by a blocked attempt. GitHub had neither a new branch nor a draft PR.

To reproduce offline, validate a retained patch against commit A, advance the target branch to commit B before the publisher checks the remote SHA, then approve the validation for A. The publisher must stop before push. Previously the dashboard displayed a generic block, and the recovery entry point only recognized Bash denials. The operator could demonstrate that the patch still worked but could not ask the coordinator to review it against B.

### Root cause

[PR #26](https://github.com/koydas/repo-orchestrator/pull/26) advanced `main` from [6913c19](https://github.com/koydas/repo-orchestrator/commit/6913c19166cb7180ec72f2bfb01d36ac61640e6b) to [ebc963d](https://github.com/koydas/repo-orchestrator/commit/ebc963d24f5235724d353771a19c06ac390545ef). Neither edited document changed upstream. Even so, the earlier validation covered a different parent and a different complete tree. The stale-base check correctly stopped publication. The missing capability was a safe transition from that block to fresh evidence.

### Chosen solution and observed results

We used [work-refresh](operations.md#refresh-after-the-default-branch-moves) on the original attempt. It verified the ticket, fetched the new tip, applied the original patch to a temporary index, checked scope and reran the same three documentation suites. The worker workspace, original index, first patch and audit history stayed intact. [ADR-0010](adr/0010-refresh-moved-base.md) records the alternatives and limits.

| Evidence | Original validation | Coordinator refresh |
| --- | --- | --- |
| Parent | `6913c19` | `ebc963d` |
| Candidate tree | `817ada4` | `396a116` |
| Patch SHA-256 prefix | `c8cc8e9a7ef5` | `c8cc8e9a7ef5` |
| Base / candidate tests passed | 155 / 157 | 155 / 157 |
| Operator decision | Consumed before the stale-base block | New validation approved separately |

The same patch bytes yielded a different candidate tree. A patch hash alone would have missed this distinction. The refresh stopped at the new approval request. It made no model call or remote write. After offline publication tests, the operator explicitly approved the refreshed candidate.

## Incident involving a generic title and missing test evidence

### Publication and symptom

After a new human approval, Task Coordinator pushed [ec0c346](https://github.com/koydas/repo-orchestrator/commit/ec0c3468e1ab27ae56f9b56075df4d104ca3ac1b) on parent `ebc963d` and created [draft #29](https://github.com/koydas/repo-orchestrator/pull/29) without another Claude run. The operator marked the draft ready. [CI](https://github.com/koydas/repo-orchestrator/actions/runs/49717933259) passed on Python 3.11 and 3.13, and [Codex reported no major issues](https://github.com/koydas/repo-orchestrator/pull/29#issuecomment-7759269123).

The title was `Implement issue #13`. The body referenced the issue and included a generic warning about agent-reported checks. Reviewers could not see what changed or that independent validation had already run.

### Root cause and chosen solution

The adapter always supplied a fixed title and body. It never read the repository's conventions and the approval path discarded the counts when calling the publisher. This particular target had no PR template. [ADR-0011](adr/0011-repository-pr-metadata.md) gives the pinned repository's templates and explicit conventions precedence and generates the missing content from the issue, changed files and verified counts.

### Replay and regression

The regression test observed the old generic title on the approval path before the fix. A local replay of the renderer against the actual base, commit and journal produced the following preview without editing the existing PR.

> **docs(m4): specify the first read-only remediation plan for D2 (#13)**
>
> - Add `docs/m4/d2-remediation-plan.md`
> - Update `docs/workflows.md`
> - Independent pytest checks on the selected suites: 155 passed on the base, 157 passed on the candidate.

The counts describe the selected pre-publication checks. They are separate from the later GitHub Actions results. The new renderer has been exercised locally and through simulated publication. See [regression tests](development.md#draft-metadata-regression).

## Iteration 5.2 — issue 30 on 2026-12-16

On coordinator revision `3a40176`, the operator selected [repo-orchestrator #30](https://github.com/koydas/repo-orchestrator/issues/30) explicitly. The batch forecast ranked #13 first by issue number. Only #30 was reserved in a fresh private journal. The YAML profile stopped at verification and required Goal and Acceptance criteria. The work policy allowed only `docs/remediation-review-checklist.md`, one ticket, one worker, 900 seconds and no label transition.

Following the [local preparation procedure](operations.md#prepare-and-check-one-workflow-issue), Claude Code 2.1.345 produced one 84-line addition in about 75 seconds with no permission denials. The worker reported 134 passing tests. Inspection confirmed the scope and the historical D2 fix order before independent testing. The roughly 1,100-word checklist could be shorter and should make clearer that the ADR counts apply to pinned historical revisions.

| Independent evidence | Observed result |
| --- | --- |
| Base / candidate tree | `ebc963d` / `7032107` |
| Patch SHA-256 prefix | `958227ba4995` |
| Markdown links | 25 checked, 0 broken |
| Three documentation suites listed above | 155 passed on base, 157 on candidate |

The private HTML snapshot showed the specification check and test totals. The attempt remained `prepared` with a `workflow_checked` event. No commit, push, PR or label change occurred. This single-repository pilot provides no publication authorization or evidence of multi-repository execution.

### Dashboard follow-up in 5.3.1

A later read-only browser review reproduced the historical forecast showing #30 waiting above its completed local verification. With the journal-first projection, #30 appears once and the 12 unattempted issues remain in a collapsed forecast. The card kept the 25 checked links and the 155 / 157 test counts. The default loopback view contained no patch text and no horizontal overflow at 1024 and 375 pixels. With `--show-patches`, the verified checklist diff stayed collapsed until expanded and scrolled within its own block. This check reused the private evidence without rerunning the agent or publishing the patch. The workflow progress table then listed #30 alone with all three milestones confirmed. The journal, saved forecast and snapshot kept their SHA-256 digests.
