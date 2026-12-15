# Iteration 2 — durable scheduling simulation

This iteration is simulation only. No executor, agent, external mutation, external credential or automatic polling is involved.

## Use

```bash
task-coordinator preview koydas --all --rules config/rules.example.json > preview.json
task-coordinator simulate --report preview.json --db coordinator-sim.sqlite
task-coordinator journal --db coordinator-sim.sqlite
```

Run `simulate` repeatedly on the same preview and SQLite file. It reserves a bounded round, records no-op simulated completions, and makes previously deferred candidates eligible for the next round. A successfully simulated activation is not reserved again. The output contains matching work-item decisions and a preview digest; `journal` shows the durable local attempts.

| Flag | Initial default | Meaning |
| --- | --- | --- |
| `--max-active` | 3 | Global active reservation limit |
| `--max-per-target` | 1 | Active reservation limit per repository |
| `--max-attempts` | 3 | Limit for one logical operation; increasing it cannot raise the first reserved budget |
| `--lease-seconds` | 300 | Simulated reservation lifetime |
| `--reserve-only` | off | Leave no-op reservations active to demonstrate bounded recovery; they become eligible only after lease expiration |

The scheduler ranks candidate priority (currently zero for the GitHub preview) and then stable source/work-item identity. Multiple matching rules on the same item are blocked as ambiguous. Each reservation checks active work-item, global and target capacity atomically under SQLite `BEGIN IMMEDIATE`, and records the attempt before simulated completion. Expired simulated leases consume an attempt and cannot be completed late. An expired simulated lease can be retried because no real external effect exists. Real attempts will require a distinct uncertain-effect reconciliation contract; **do not reuse this retry behavior for real effects**.

Logical identity is source, work item, target, rule, action and the current matched-rule activation explanation. GitHub issue and repository references are normalized to lowercase at discovery and when reading a preview (including older mixed-case previews); a preview containing the same issue under two case variants is rejected before reservations. This does not normalize case-sensitive labels or rule names, and does not yet handle repository renames. Changes to unrelated labels, display title, timestamps or priority do not rearm a successful simulated operation. This is not yet a provider revision or explicit reactivation contract. Re-entering the same eligibility conditions does not automatically rearm it; a future real executor must use meaningful provider revision or explicit activation identity.

The SQLite file is simulation-only. It stores execution metadata, not titles, bodies, credentials or external business-state records. It is local and must not be published. The public dashboard's per-build simulation uses a fresh temporary database and displays decisions for that round only.

## Tests and exit criteria

Offline tests cover priority/capacity, ambiguous matches, active work-item exclusion, duplicate suppression across restart, concurrent reservation, expired-lease recovery and frozen retry budget. The same fixture can be simulated twice on one database to demonstrate completed operations are not re-reserved.

See [ADR-0003](adr/0003-execution-journal.md) and [ADR-0006](adr/0006-global-scheduling.md) for the broader design. The next increment is the private read-only [local operations dashboard](operations.md) on top of these simulation records; real action integration follows with trusted scope checks, isolation and separate side-effect reconciliation.
