# Oracle comparison and DX notes (Phase B)

Status: Phase B, after the frozen Phase A oracle in `oracle.md`.
Direct reading remains the control; the CLI output below is compared
against it, never the reverse. No application output was used as an
acceptance standard.

## Conditions of the direct comparison

- Same sources for both routes: the closed bundle
  (`evidence_bundle/`, snapshot
  `df2547eea338533ec38f5f1227cebd2a21b1454fff4b459e5cf08870869292d9`,
  milestone `d89e6c69…`) and nothing outside it. No live checkout, Git
  state, or network data was available to either route.
- Direct route: read the S58 plan, all seven reviews (T05 has two),
  five manifests, three task checkpoints plus `S58-CLOSE-C1`, and
  `p3-conformance.md` in the bundle, as recorded in `oracle.md`.
- CLI route: fresh projection rebuilt from the bundle with
  `build-projection`, then `report-task` for S58-T01…S58-T06 and
  `report-sprint`. A second fresh projection was built at a different
  output path and all reports re-run for the determinism check.
- Questions put to both routes: for each task, what is the route, the
  authorized (final) review round, and the route-correct checkpoint
  status; why is T03 supported; why is T05 supported despite its first
  round; and what is the sprint-level picture.

## Verdict comparison, gate by gate

All six task verdicts and the sprint verdict match the oracle:
`SUPPORTED` for S58-T01…T06, sprint `SUPPORTED` with counts
`SUPPORTED=6 GAP=0 CONFLICT=0 UNKNOWN=0`. The differences below are in
explanation depth and presentation, not in verdicts.

| # | Gate / task | Oracle expectation | CLI output | Difference |
|---|---|---|---|---|
| 1 | Review, all tasks | SUPPORTED via authorized PASS (T05 via round 2) | SUPPORTED; T05 round 1 shown as `HISTORY`, round 2 as authorized PASS | None in verdict. T05 chronology matches exactly. |
| 2 | Manifest, T01–T03 (F) | SUPPORTED, required and present, snapshot bound | SUPPORTED, "snapshot_sha256 bound", citation at the manifest `snapshot_sha256` line | None in verdict. Reason does not restate base or scope size (see D2). |
| 3 | Manifest, T04/T06 (L+R) | Present in the bundle (`a8653ce8…`, `5a12e877…`) but not gate-required | Gate `NOT_APPLICABLE`; reason notes "1 manifest row(s) present but not gate-required" | Presentation difference: a reader scanning only the Gates list sees `NOT_APPLICABLE` and may infer "no manifest", while the reason and direct reading show a present, hash-bound manifest. |
| 4 | Manifest, T05 (L+R) | N/A by design; no byte-equality claimed | `NOT_APPLICABLE`, "route L+R requires no candidate manifest" | None in verdict. The no-byte-equality limit itself is absent from the report (see D4). |
| 5 | Checkpoint, T01–T03 (F) | SUPPORTED only with the full matching chain: parent = manifest base, commit, scope counts (4/6/2), snapshot recomputed exact | SUPPORTED, reason "checkpoint cites the authorized review and candidate manifest", citation at checkpoint line 10 with the commit id | Verdict-none; grounds thinner. Commit ids (`2bb1675c…`, `9e2b44af…`, `2e44b19b…`) are correct, but parent/scope/snapshot recomputation is not stated and had to be verified in the checkpoint records directly (see D2). |
| 6 | Checkpoint, T04–T06 (L+R) | N/A; CLOSE-C1 / close-stack commits are not task checkpoints | `NOT_APPLICABLE`, with the explicit reason that `S58-CLOSE-C1.md` is a distinct identity, "never a task checkpoint substitute" | None. This matches the oracle's strongest caution verbatim in substance. |
| 7 | Snapshot / coverage gates | Full presence for required scopes; out-of-scope scopes are not gaps | `SUPPORTED` gates; snapshot citation is the whole `docs/sprint-plans/sprint-58.md` with no line | Citation precision difference only (see D5). |
| 8 | T03 recheck (mandatory) | SUPPORTED: R1 PASS + manifest `67b535be…` (base `9e2b44af…`, 2 paths) + checkpoint `2e44b19b…` on that base | SUPPORTED with the same review line, manifest `snapshot_sha256` line, checkpoint line 10 and commit `2e44b19b…` | None in verdict; same thin-grounds note as #5. |
| 9 | T05 recheck | R1 `changes_requested` retained as history, R2 PASS authorized, no manifest/checkpoint demanded | R1 `HISTORY` ("round 1 concluded changes_requested; superseded history"), R2 SUPPORTED, authorized round 2 | None in verdict. R1's two findings and R2's stated limits are not summarized (see D4). |
| 10 | Sprint aggregate | `SUPPORTED` only because all six tasks are supported; per-verdict counts preserved | `SUPPORTED`, counts `SUPPORTED=6 GAP=0 CONFLICT=0 UNKNOWN=0`, all six task bodies embedded | None. |

Citation retrace: every citation in the six task reports (25 claim
citations, including repeats of the plan file) was reopened in the
bundle. Each file's SHA-256 matches the digest printed in the report,
each line-cited location holds the deciding text (review verdict line,
manifest `snapshot_sha256` field, or checkpoint manifest-reference
line), and each checkpoint commit id matches the bundle chain and the
checkpoint record. The sprint report embeds the same claim bodies.

## Variant comparison

Oracle variants were fixed in Phase A. CLI-side variant behaviour was
observed through the repository's assess/report tests (16 passed:
`tests/test_assess.py`, `tests/test_report.py`, 4.49 s) and one live
unknown-task probe; see the limit on end-to-end variant probing below.

| Variant | Oracle | Observed CLI/Function behaviour | Match |
|---|---|---|---|
| Missing checkpoint, coverage confirmed-missing | GAP | `test_missing_checkpoint_confirmed_by_coverage_is_gap` → verdict and gate GAP | Yes |
| Partial coverage | UNKNOWN | `test_partial_checkpoint_coverage_is_unknown` → UNKNOWN | Yes |
| Checkpoint citing another candidate | CONFLICT | `test_checkpoint_citing_another_candidate_is_conflict` → CONFLICT | Yes |
| Stale PASS, current candidate evidence gone (manifest confirmed-missing) | GAP | `test_stale_pass_without_current_candidate_is_gap` → manifest GAP, verdict GAP | Yes |
| Earlier PASS superseded by later non-PASS | GAP, earlier round HISTORY | `test_earlier_pass_superseded_by_later_nonpass_is_not_authorized` → GAP with first ground HISTORY | Yes |
| Superseded task with no PASS round | GAP | `test_superseded_task_without_pass_round_is_gap` → GAP | Yes |
| Unknown task id (live CLI probe, `S58-T99`) | UNKNOWN, a limit not a crash | Renders a report: verdict UNKNOWN, identity gate UNKNOWN ("no task row…"), exit 0 | Yes (see DX note on exit 0) |
| Superseded round in same cycle (real T05 case) | History, not conflict | `HISTORY` ground beside authorized R2 PASS | Yes |

No rightful `UNKNOWN` was converted into an application error anywhere
in these observations: partial coverage and undeterminable identity
surface as `UNKNOWN` verdicts with reasons, not exceptions.

## Determinism recheck

Matches the oracle. Two fresh projections built at different output
paths are byte-identical to each other and to the pre-existing
`data/projection.db` (SHA-256 `c709ee4c…e7f9` for all three). All seven
reports re-run from the second projection are byte-identical to the
first run (`cmp` clean for S58-T01…T06 and sprint). Report content
contains no timestamps or machine paths.

## Cases where direct reading beat the CLI

- **Checkpoint matching chain (T01–T03).** The oracle grounds require
  parent = manifest base, commit identity, path counts, and snapshot
  recomputation. The report's reason ("checkpoint cites the authorized
  review and candidate manifest") plus a line-10 citation and commit
  id do not state these; verifying them still meant opening the three
  checkpoint records. The CLI verdict was right, but the verification
  work was the same as direct reading.
- **T05 limits.** The report correctly shows R1 as HISTORY and R2 as
  the authorized PASS, but R1's two findings (the overstated 9.6 proof
  sentence, the wrong 9.2 cross-reference) and R2's limits (no byte
  hash recorded for round 1, wheel tests not re-run) appear only in
  the source reviews. A reader of the report alone would not learn
  that byte-equality with R1 is explicitly unclaimed.
- **T04/T06 manifests.** Direct reading shows full present manifests
  with snapshot ids and, for T06, a review that recomputed all 12
  hashes. The report folds this into a `NOT_APPLICABLE` gate whose
  reason mentions one present row; the provenance detail is thinner
  than the sources.
- **Snapshot gate precision.** Several grounds cite the entire S58
  plan file with no line, where direct reading goes straight to the
  bundle manifest's snapshot id. The file digest still verifies, but
  the pointer is coarser than the report's own best citations.

In the other direction, the CLI was uniformly faster at producing the
per-task verdict table with hash-verified pointers, and it applied the
authorized-round and CLOSE-is-not-a-checkpoint rules consistently
without the reader having to re-derive them per task.

## DX notes: steps, errors, retracing

Conditions: Windows workstation, the repository `.venv`, bundle and
projection paths as above. Times are single observations on this
machine, not thresholds and not a speed claim.

- **Entrypoint friction.** The documented `evidence-graph` script was
  absent from `.venv/Scripts`, and `python -m evidence_graph.cli`
  failed until `PYTHONPATH=src` was set (the package is not installed
  in this venv; tests use the same `pythonpath` setting). Two failed
  invocations were retraced via `pyproject.toml` (`[project.scripts]`)
  and the README install section. Working form thereafter:
  `PYTHONPATH=src .venv/Scripts/python.exe -m evidence_graph.cli …`.
  Whether the documented `uv run` / wheel-install route works offline
  in this venv was not tried and is **UNCONFIRMED**.
- **Run cost.** `build-projection` ≈ 0.8–0.9 s per build; seven report
  invocations ≈ 6.5 s total (roughly 0.9 s each, dominated by process
  startup); assess+report test files 16 passed in 4.49 s.
- **Direct-reading cost, for comparison.** Reaching the same
  gate answers directly took a sequence of bundle reads (manifest,
  plan, four checkpoint records, review heads/verdicts, manifest scope
  extraction) — more steps, but those steps also produced the
  verification depth listed above. No wall-clock claim is made for
  the direct route; steps were counted, not timed as a benchmark.
  After the CLI run, verifying its grounds (25 citations) still
  required reopening the bundle documents, so the CLI saved the
  *search*, not the *verification*.
- **Confusion retraced.** (1) The missing entrypoint, above.
  (2) `NOT_APPLICABLE` for T04/T06 manifests initially reads as
  "absent"; the reason text resolves it. (3) An unknown task renders
  an UNKNOWN report with exit code 0 — documented behaviour, but a
  shell pipeline gets no failure signal; noted as a scripting-DX
  observation, not a verdict error.
- **Trace targets.** The S59 T03 record's projection facts (five
  manifests with T05 absent by design, four checkpoint records with
  CLOSE-C1 distinct, byte-identical rebuilds, no verdict column in the
  projection) and the T05 record's authorized-round/HISTORY rules are
  consistent with everything observed via the CLI. These records were
  consulted only in this phase, as trace targets; the oracle above
  does not depend on them.

## Differences summary

No verdict differences were found: 6/6 tasks and the sprint match the
frozen oracle, all variants match their oracle expectations at the
level they were probed, and determinism holds byte-for-byte. Every
difference found is explanatory: thinner ground reasons than the
oracle's verification chain (D2/#5), provenance folded into
`NOT_APPLICABLE` reasons (#3), source-only limits not surfaced (#9),
coarse snapshot citations (#7), plus the entrypoint friction above.

## Limits and UNCONFIRMED claims

- **S58-sample limits.** One sprint, one bundle format
  (`evidence-bundle/1`), six tasks, five of them single-round; only
  T05 exercises multi-round authorization. T06's candidate scope
  includes all eight T04 paths, so overlap handling is observed only
  in this one configuration. Separately provided snapshot documents
  (T05 R1, the checkpoint records) rest on provided copies with no
  repository-blob corroboration, bounding what any route can prove.
- **Variant probing level.** GAP/CONFLICT/UNKNOWN variant verdicts
  were verified through the Function-level tests and the live
  unknown-task probe, not by running the CLI end-to-end against
  tampered bundle copies. End-to-end CLI behaviour on edited bundles
  is **UNCONFIRMED** here.
- **`uv run` route UNCONFIRMED** (see DX notes).
- **Citation count.** A prior record mentions 30 openable citations
  for this report set; a recount here finds 25 claim citations across
  the six task reports, all verified. The counting method behind the
  other figure is **UNCONFIRMED** and was not pursued, as every
  citation actually present retraces cleanly.
- Ground thinness appears to originate in the Function reasons that
  the renderer copies verbatim (per the README report section), i.e.
  it is a property of the assessment output design, not a rendering
  loss. This is stated as documented design, observed consistently in
  all reports.
- No speed threshold is set or claimed, and no improvement over direct
  reading is asserted beyond the step/time observations above.
