# Oracle expectations from direct reading (Phase A)

Status: **Phase A complete — written before any CLI report execution or
reading of any generated report.** No `report-task` / `report-sprint`
command was run, and no generated report was read, before this file was
written. Subsequent comparison is in `comparison-and-dx.md`.

Method: the bundle documents below were read directly. Expectations were
derived from those documents plus the acceptance criteria for route,
verdict vocabulary, and the oracle/DX task (criteria 2, 3 and 5 of the
S59 plan). S59 implementation records/reviews were not used as the oracle
source. Direct reading remains the control; application output is never
the acceptance standard.

## Sources read directly in Phase A

- `evidence_bundle/manifest.json` — snapshot identity, inventory,
  coverage scopes, chain, limitations.
- `evidence_bundle/documents/docs/sprint-plans/sprint-58.md` — task
  routes and claims (lines 18–24 for the six atomic tasks).
- `evidence_bundle/documents/docs/PLAN.md` — claims-plan only; not used
  as a substitute for per-gate evidence.
- Task reviews for T01–T06, including both T05 rounds:
  `artifacts/sprint-58/reviews/S58-T01-R1.md`,
  `S58-T02-R1.md`, `S58-T03-R1.md`, `S58-T04-R1.md`,
  `S58-T05-R1.md`, `S58-T05-R2.md`, `S58-T06-R1.md`.
- Task manifests where present: `S58-T01-R1.manifest.json`,
  `S58-T02-R1.manifest.json`, `S58-T03-R1.manifest.json`,
  `S58-T04-R1.manifest.json`, `S58-T06-R1.manifest.json`
  (no T05 manifest exists; see below).
- Checkpoint records `S58-T01-C1.md`, `S58-T02-C1.md`, `S58-T03-C1.md`
  and the distinct sprint-close record `S58-CLOSE-C1.md`.
- `artifacts/sprint-58/p3-conformance.md` (T06 verification metadata).

## Snapshot and coverage oracle

- Bundle format `evidence-bundle/1`; snapshot id
  `df2547eea338533ec38f5f1227cebd2a21b1454fff4b459e5cf08870869292d9`;
  milestone/range `35c82393785a22284a9445086de05cf0bd9c4122..d89e6c69bbe684a9e14660392d185cf85060a136`
  (7 commits: 3 task-checkpoints, 3 close-stack, 1 sprint-close).
- 19 documents are `present`: 2 claims plans, 7 reviews (T05 has two),
  5 manifests (none for T05), 4 checkpoint records (T01–T03 plus
  CLOSE-C1), and `p3-conformance.md`.
- Recorded out-of-scope scopes are **not** missing evidence:
  T05 manifests (route requires none), per-task checkpoints for
  T04–T06 (light routes), worker attempt summaries, the supplementary
  P3 review, and any unlisted path (exact-path coverage only).
- Limitations that bound every expectation below: separately provided
  snapshot documents rest on the provided copies (no repository blob
  corroborates them, no revision identity is claimed); the live
  `docs/PLAN.md` differs from the milestone revision in the bundle;
  historical candidate digests inside documents are distinct from the
  bundle snapshot id and must not be conflated with it.

## Verdict vocabulary used for expectations

- `SUPPORTED` — sufficient fitting evidence for the claim.
- `GAP` — coverage confirms the required scope was checked, but fitting
  evidence is missing or a current source records the gate as not met.
- `CONFLICT` — applicable sources determinably contradict each other
  (for example a checkpoint bound to a different candidate).
- `UNKNOWN` — coverage, identity, or facts are insufficient to resolve.
  A rightful `UNKNOWN` is a limit of the snapshot, never by itself an
  application error.

## Per-task, per-gate oracle

Routes are from the S58 plan task lines: T01–T03 are `F`; T04–T06 are
`L+R`. For `F`, a qualifying PASS review and a matching checkpoint after
that PASS are both required; the checkpoint must match the review
manifest, base, commit, and scope. For `L+R`, the review is required and
a per-task checkpoint is not applicable.

| Task | Route | Review expectation | Manifest expectation | Checkpoint expectation | Overall |
|---|---|---|---|---|---|
| S58-T01 | F | `SUPPORTED`: R-S58-T01 round 1 PASS, `advance: true` (`reviews/S58-T01-R1.md:3-7`) | Present and required: snapshot `ce0f4e5f…e36`, base `35c82393…`, 4 paths (`S58-T01-R1.manifest.json`) | Required and matching: C1 commit `2bb1675c…`, parent = manifest base, snapshot recomputed exact, 4/4 paths in worktree and HEAD tree (`checkpoints/S58-T01-C1.md`) | `SUPPORTED`, full coverage |
| S58-T02 | F | `SUPPORTED`: R-S58-T02 round 1 PASS, `advance: true` (`reviews/S58-T02-R1.md:3-7`) | Present and required: snapshot `0d5ab4b9…4ff`, base `2bb1675c…`, 6 paths | Required and matching: C1 commit `9e2b44af…`, parent = manifest base, snapshot exact, 6/6 paths (`checkpoints/S58-T02-C1.md`) | `SUPPORTED`, full coverage |
| S58-T03 | F | `SUPPORTED`: R-S58-T03 round 1 PASS, `advance: true` (`reviews/S58-T03-R1.md:3-7`) | Present and required: snapshot `67b535be…b0ade`, base `9e2b44af…`, 2 paths (`invoke.py` modified, `test_tool_invoke.py` added) | Required and matching: C1 commit `2e44b19b…`, parent = manifest base, snapshot exact, 2/2 paths (`checkpoints/S58-T03-C1.md`). This is the mandatory cross-check task. | `SUPPORTED`, full coverage |
| S58-T04 | L+R | `SUPPORTED`: R-S58-T04 round 1 PASS, `advance: true`, route recorded as L+R with no full-route checkpoint (`reviews/S58-T04-R1.md:3-7`) | Present although the light route does not depend on it: snapshot `a8653ce8…82b4b`, base `2e44b19b…`, 8 paths | **Not applicable.** No per-task checkpoint is required. The close-stack commit `3c13adb5…` in `S58-CLOSE-C1.md` is a delivery commit, not a T04 checkpoint, and must not be presented as one. | `SUPPORTED` on the review gate; checkpoint gate N/A |
| S58-T05 | L+R | `SUPPORTED` via the authorized round: R1 `changes_requested` (`advance: false`, two findings) is superseded in the same cycle R-S58-T05 by R2 PASS (`advance: true`). R1 remains history, not a conflict (`reviews/S58-T05-R1.md:14-16`, `S58-T05-R2.md:14-16` and its resolution section) | **Not applicable:** both rounds state no frozen-snapshot manifest is required; bundle coverage records T05 manifests as out-of-scope by design. No byte-equality claim is made (R2 states no round-1 byte hash was recorded) | **Not applicable.** Neither the T05 delivery commit `dbc8e226…` nor the sprint-close record `S58-CLOSE-C1.md` (filed under `checkpoints/` but identifying the sprint-close, not T05) is a T05 checkpoint. | `SUPPORTED` via R2; R1 visible as superseded history; manifest and checkpoint gates N/A |
| S58-T06 | L+R | `SUPPORTED`: R-S58-T06 round 1 PASS, `advance: true`, L+R with no full-route checkpoint (`reviews/S58-T06-R1.md:3-15`) | Present: snapshot `5a12e877…0fc`, base `2e44b19b…`, 12 paths (the 8 T04 paths plus 4 docs); review recomputed all 12 hashes | **Not applicable.** The close-stack commit `7d12736e…` is a delivery commit, not a T06 checkpoint. | `SUPPORTED` on the review gate; checkpoint gate N/A |

Grounds that must be traceable for T01–T03: review identity
(task/cycle/round/reviewer), manifest snapshot id and base, and the
checkpoint commit/parent/scope — all three must agree. Grounds for T05
must show the R1 → R2 chronology within one cycle and must not credit
byte-equality or a manifest the sources do not provide.

## Sprint-level oracle

All six tasks are `[x]` in the S58 plan with the routes above. If every
required gate above is supported, the only permissible aggregate label
is `SUPPORTED` (6 of 6), while counts/reasons per non-supported verdict
must remain visible if any gate were not supported. An aggregate label
is an explanation of snapshot consistency, not a completion decision.

## Variant oracle (expected before seeing any CLI behaviour)

| Variant | Construction | Expected verdict | Rationale |
|---|---|---|---|
| Missing, scope checked | A required review (or required manifest/checkpoint for an `F` task) is absent while coverage confirms that scope was checked | `GAP` | Coverage confirms the required scope was inspected but fitting evidence is missing |
| Missing manifest, route needs none | T05-style task with no manifest on an L+R route | Not a gap; gate N/A | The route requires no frozen-snapshot manifest; absence is by design |
| Missing checkpoint, light route | T04–T06-style task with no per-task checkpoint | Not a gap; gate N/A | Light routes have no per-task checkpoint |
| Partial / not granted | Coverage is partial, a source was not granted, or identity/coverage cannot be established | `UNKNOWN` | Insufficient coverage or identity to resolve; a limit, not an application error |
| Conflict | Checkpoint/review is determinably bound to a different candidate, base, snapshot, or scope than the claim asserts (e.g. presenting CLOSE-C1 or a close-stack delivery commit as a per-task checkpoint) | `CONFLICT` | Applicable sources determinably contradict the matching claim |
| Superseded history | An earlier round in the same cycle was validly replaced by a later authorized round for the corrected candidate (T05 R1 → R2 pattern) | Earlier round = history, no conflict; verdict follows the authorized later round | Valid supersession inside one cycle/candidate is chronology, not contradiction |
| Stale PASS, current gap determined | Only a PASS for an earlier candidate exists, the current candidate is known, and coverage confirms no current qualifying PASS | `GAP` | A stale PASS does not support a different candidate, and the current evidence is determinably missing |
| Stale PASS, candidate undeterminable | Only a PASS for an earlier candidate exists and the current candidate or coverage cannot be determined | `UNKNOWN` | Insufficient identity/coverage to resolve whether current evidence is missing |
| Digest mismatch | A filed document's bytes do not match its recorded digest | The mismatched file is not valid evidence; the affected claim falls to `GAP` if coverage was otherwise checked, or `CONFLICT` for any assertion that it matches | Invalid evidence cannot support a claim; the affected part must be reported |

## Determinism oracle

Rebuilding the projection from the same bundle and re-running reports
must yield the same snapshot id and the same report content and
ordering, independent of runtime, machine location, and input file
order. Any difference is a Phase B finding to record, not something to
explain away after the fact.

## Limits already visible in Phase A

- Separately provided snapshot documents (T05 R1; T01–T03 and CLOSE
  checkpoint records) have no repository-blob corroboration in the
  bundle; their identity rests on the provided copies.
- T05 R2 did not re-run wheel/pytest blocks and claims no byte-level
  equality with R1; the oracle therefore credits the PASS verdict, not
  byte identity.
- The bundle covers exactly one sprint snapshot (S58 at `d89e6c69…`);
  nothing here generalizes to other sprints, formats, or live sources.
- `docs/PLAN.md` in the bundle is a claims statement at the milestone
  revision; it is not per-gate evidence.
