# Evidence Graph

An independent consumer package built on [Codology](https://github.com/triet4p/codology)
declarations: typed object types, links, and governed read-only functions
over evidence records.

## Status

The package layout, build configuration, and the `evidence-graph` command
entry point exist, and the closed offline evidence bundle under
`evidence_bundle/` can be validated and summarized from its own bytes
(see below). The remaining consumer runtime wiring is not implemented yet.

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

## Usage

```bash
evidence-graph --version
```
