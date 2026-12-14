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
Codology declarations and links (see below), and each task's gate evidence
can be assessed through a governed read-only Function over that ontology
(see below).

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

## Usage

```bash
evidence-graph --version
evidence-graph build-projection --bundle evidence_bundle --output data/projection.db
```
