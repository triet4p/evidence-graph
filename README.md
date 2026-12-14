# Evidence Graph

An independent consumer package built on [Codology](https://github.com/triet4p/codology)
declarations: typed object types, links, and governed read-only functions
over evidence records.

## Status

The package layout, build configuration, and the `evidence-graph` command
entry point exist, and the closed offline evidence bundle under
`evidence_bundle/` can be validated and summarized from its own bytes
(see below). The bundle can also be rebuilt into a deterministic SQLite
projection (see below), and the projection can be read through typed
Codology declarations and links (see below), each task's gate evidence
can be assessed through a governed read-only Function over that ontology
(see below), and those Function results can be rendered as explainable
per-task and whole-sprint reports (see below).

## Requirements

- Python 3.13 or newer
- The Codology runtime, installed from its wheel file (Codology is not
  published to a package index):

```bash
uv pip install --no-index --no-deps codology-0.1.0-py3-none-any.whl
uv pip install --no-index .
```

## Evidence bundle

`evidence_bundle/` holds a closed offline evidence bundle: `manifest.json`
(format `evidence-bundle/1`) plus the captured documents under `documents/`,
preserving their source-relative paths. The manifest records the source
repository and fixed milestone/range, per-document role, provenance
(tracked-in-repo revision or separately-provided snapshot), content SHA-256
digests and sizes, a coverage statement (present / partial /
confirmed-missing / out-of-scope, exact-path only), limitations, and a
snapshot ID recomputable from the document bytes alone.

Validate or summarize a bundle copy without any checkout or network access:

```python
from pathlib import Path

from evidence_graph.bundle import summarize_bundle, validate_bundle

report = validate_bundle(Path("evidence_bundle"))
assert report.ok  # every digest matches; see report.affected_scope otherwise
summary = summarize_bundle(Path("evidence_bundle"))
print(summary["snapshot_id"])
```

A digest mismatch invalidates only the affected document and names it in
`affected_scope`; out-of-scope absences (for example a manifest the applicable
route never requires) are recorded as coverage, not treated as gaps. Nothing
in the bundle is filled in from live sources at read time.

## Projection

The bundle can be rebuilt into a SQLite database holding the sprint,
its tasks and routes, review rounds, candidate manifests, checkpoint
records, coverage, source chain, and limitations as separate rows.
Every row carries bundle-relative provenance (`source_path` plus
`source_sha256`): rows are keyed by exact source identity, so several
rounds for one task — or a review and the same-named manifest — stay
distinct rows. The projection records identity and provenance only.

```bash
evidence-graph build-projection --bundle evidence_bundle --output data/projection.db
```

Rebuilding identical bundle bytes yields an identical database file;
an invalid bundle is rejected before any output is touched.

## Ontology and typed reads

The projection tables are declared as six Codology object types —
sprint, task, review round, candidate manifest, checkpoint record and
source document — linked sprint → task → review/candidate/checkpoint →
source document. Binding seals the mapping to one exact projection
file through preflight; a file whose schema does not match is refused
unchanged. Typed reads and link traversal go through the governed
query and edge-execution paths only, and an edge the projection does
not contain stays absent: nothing is synthesized at read time. Each
bound table carries deployment partition columns for the binding
(tenant is its sprint, scope is its bundle snapshot, version is the
immutable revision 1); they carry no evidence content.

```python
from pathlib import Path

from evidence_graph.binding import bind
from evidence_graph.model import SPRINT, TASK, Sprint, Task

wiring = bind(Path("data/projection.db"))
sprint = wiring.read_all(SPRINT, Sprint).rows[0]
tasks = wiring.traverse_many(SPRINT, sprint, "tasks", TASK, Task)
```

## Evidence assessment

A governed read-only Function assesses one task at a time over the typed
projection plus the bundle documents its rows name. Document bytes count
only when their SHA-256 matches the projection row identifying them, so
every verdict cites hash-verified grounds: bundle-relative path plus the
line, field or commit that decides it, with the route, the authorized
review round, and the snapshot/coverage binding. Full-route tasks need an
authorized PASS review round (the highest PASS round with no later
non-PASS round; superseded rounds stay as history, and a stale PASS never
supports another candidate), a candidate manifest for that round, and a
checkpoint citing that candidate. Light-route tasks need the authorized
PASS review only: no manifest or per-task checkpoint is demanded, and a
sprint-close record is a distinct identity, never a substitute.

Each required gate is `SUPPORTED`, `GAP` (coverage confirms the required
scope was checked and the evidence is missing or recorded unmet),
`CONFLICT` (a demonstrable mismatch between hash-verified sources), or
`UNKNOWN` (candidate, coverage or content undetermined). The task verdict
follows the same precedence, so an aggregate label never hides a
non-SUPPORTED gate; grounds always list every round examined.

```python
from pathlib import Path

from evidence_graph.assessment import assess_sprint, assess_task

assessment = assess_task(Path("data/projection.db"), Path("evidence_bundle"), "S58-T01")
print(assessment.verdict, assessment.authorized_round)
report = assess_sprint(Path("data/projection.db"), Path("evidence_bundle"))
print(report.verdict, dict(report.counts))
```

The pinned runtime's `call_function` import path also needs the wheel's
`host` extra dependency (`argon2-cffi`) present in the environment.

## Reports

Per-task and whole-sprint reports render the assessment Function results
above; neither the CLI nor the renderer computes a conclusion of its own.
Verdicts, gate statuses, grounds, citations and their order are copied
from the Function result verbatim, so a non-`SUPPORTED` gate is never
hidden behind an aggregate label.

Install from the pinned wheel, offline, before building or reporting
(verify the wheel SHA-256 first; the pinned wheel is
`codology-0.1.0-py3-none-any.whl` with SHA-256
`0b9c9363fbf74e627c901849712485592e541fefb18c3b32d75aca8ac8ef20d8`):

```bash
uv pip install --no-index --no-deps codology-0.1.0-py3-none-any.whl
uv pip install --no-index --no-deps .
```

Then rebuild the projection from the closed bundle and render reports
from it. Omitting `--output` prints the report to stdout; with
`--output` the command writes the report file and prints a one-line
summary (`task=... verdict=... snapshot=...`, or the sprint snapshot,
aggregate verdict and per-verdict counts).

```bash
evidence-graph build-projection --bundle evidence_bundle --output data/projection.db
evidence-graph report-task --database data/projection.db --bundle evidence_bundle --task S58-T01 --output reports/task.md
evidence-graph report-sprint --database data/projection.db --bundle evidence_bundle --output reports/sprint.md
```

The same rendering is available as a library call over an assessment the
caller obtained from the Function:

```python
from evidence_graph.assessment import assess_sprint, assess_task
from evidence_graph.report import render_sprint_report, render_task_report

print(render_task_report(assess_task(Path("data/projection.db"), Path("evidence_bundle"), "S58-T01")))
print(render_sprint_report(assess_sprint(Path("data/projection.db"), Path("evidence_bundle"))))
```

Each claim in a report repeats the task route, the authorized review
round, the snapshot ID and the coverage gate status, then gives:

- `citation`: where the Function ground was read, in the format
  `documents/<source_path>[:<line>] (sha256=<hex>; commit=<hex>)`. The
  `documents/` prefix is relative to the bundle directory you passed with
  `--bundle`, so the citation opens the captured document in that bundle
  at the recorded line (the line that decides the claim, for example the
  verdict line or a manifest `snapshot_sha256` field). The line is omitted
  when the Function recorded none, and the commit is shown only when the
  ground carries one. `(none recorded)` means the Function result carries
  no source for that claim.
- `reason`: the Function ground's own detail, verbatim.
- `missing`: what the claim lacks, worded from its status — none recorded
  for `SUPPORTED`; required evidence missing or unmet for `GAP`; a
  reconciling determination for `CONFLICT`; a determination from
  coverage, identity or content for `UNKNOWN`; not required under the
  route for `NOT_APPLICABLE`; and, for `HISTORY`, a superseded round that
  supplies no authorized claim.

How to read the verdicts:

| Verdict | Meaning |
|---|---|
| `SUPPORTED` | The required evidence is present and hash-verified for the claim. |
| `GAP` | Coverage confirms the required scope was checked, but the evidence is missing or is recorded unmet. |
| `CONFLICT` | Hash-verified sources demonstrably disagree (for example a checkpoint citing another candidate). |
| `UNKNOWN` | Coverage, candidate identity or content is undetermined, so the Function records no conclusion. This is a statement about the evidence available, not a failure substituted for one. |

`NOT_APPLICABLE` appears only as a gate status (the recorded route does
not require that gate) and `HISTORY` only as a ground status (a superseded
round kept for chronology). A task verdict is `SUPPORTED` only when every
required gate is supported; a sprint verdict is `SUPPORTED` only when
every task is `SUPPORTED`, and the sprint report always keeps the
per-verdict counts and every per-task claim beside the aggregate label.

Scope limits:

- Reports read only the projection passed with `--database` and the
  bundle passed with `--bundle`. They never read a live checkout, Git
  state, network or clock, edit any source, or fill a missing document in
  from outside the bundle; the only writes are the projection rebuild
  (`build-projection`) and the report file named by `--output`.
- A report explains the consistency of gate evidence inside one offline
  snapshot (bundle format `evidence-bundle/1`, one sprint per
  projection). It creates no review verdict, checkpoint, approval,
  commit or completion decision, and it does not replace any of those.
- Deterministic: rebuilding the projection from the same bundle bytes and
  re-running a report yields byte-identical report content at any output
  location. Ordering is fixed (Function claim and task order, sorted gate
  names, fixed counts order), text is UTF-8 with LF endings, and reports
  contain no timestamps, machine paths or `tmp` locations. An unknown
  task ID still renders a report whose claim is `UNKNOWN`.

## Usage

```bash
evidence-graph --version
evidence-graph build-projection --bundle evidence_bundle --output data/projection.db
evidence-graph report-task --database data/projection.db --bundle evidence_bundle --task S58-T01 --output reports/task.md
evidence-graph report-sprint --database data/projection.db --bundle evidence_bundle --output reports/sprint.md
```
