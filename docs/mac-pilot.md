# macOS pilot — from GitHub issue to local patch

On 2026-12-15 (Montreal), the third run produced a documentation patch that passed **157 target documentation tests**. The second run also produced a patch, but one test found a broken link. Both attempts ended in `prepared`. That state tells the operator a scoped patch is available for inspection. It says nothing about the test result.

## What stayed fixed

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

## What remains unverified

The [coordinator CI run](https://github.com/koydas/task-coordinator/actions/runs/49688009122) at `67acfac` passed 39 tests and Ruff. It checked the packaged prompt and adapter behavior offline. It did not run the live pilot or the target's documentation tests.

This was a design ticket. It did not exercise a worker writing a failing test before a code fix. The passing checks do not establish the correctness of every design assumption, including the proposed change in finding attribution. Human review remains open. The pilot did not test Ollama, live draft publication, concurrent repositories or the full sandbox isolation boundary. No automatic independent verification gate was added.
