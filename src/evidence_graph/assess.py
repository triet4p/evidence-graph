"""Assess one task's gate evidence through a governed read-only Function.

The assessment Function runs over the typed ontology bound to the SQLite
projection: it reads the sprint, task, review-round, candidate-manifest and
checkpoint-record rows through the Function read gate, and reads the bundle
documents those rows name. A document's bytes are trusted only after their
SHA-256 matches the projection row that identifies them, so every ground
cites a hash-verified source by bundle-relative path plus the line, field or
commit that decides it.

Verdicts follow the route the sprint plan assigns to the task:

- A full-route task needs an authorized PASS review round, a candidate
  manifest for that same round, and a checkpoint record that cites that
  candidate. The authorized round is the highest PASS round with no later
  non-PASS or undetermined round; an earlier PASS superseded by a later
  round is stale history, never support for another candidate.
- A light-route task needs the authorized PASS review only. Its route
  demands no candidate manifest and no per-task checkpoint, so neither
  absence is a gap, and a sprint-close record (a distinct identity) never
  stands in for a task checkpoint.

Each required gate is SUPPORTED, GAP, CONFLICT or NOT_APPLICABLE. A gate is
GAP only when coverage confirms the required scope was checked and the
evidence is missing or recorded unmet; CONFLICT only on a demonstrable
mismatch between hash-verified sources; UNKNOWN when the candidate,
coverage or a document's content cannot be determined. The task verdict is
CONFLICT if any gate conflicts, else GAP if any required gate is a gap,
else UNKNOWN if any required gate is undetermined, else SUPPORTED, so an
aggregate label never hides a non-SUPPORTED gate. Gate grounds always list
every round and record examined, including superseded history.

The Function result is the canonical JSON assessment text: the pinned call
gate binds the declared result type to a scalar ``FieldCodec`` (a structured
``Value`` result hint cannot be delivered by such a codec), so the wrapper
decodes that text into the typed ``Assessment`` dataclass and validates the
verdict vocabulary on both sides of the call.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

from codology import DefinitionKey, OrderBy
from codology.declarations import Function, Module
from codology.host.read.function_call import FunctionContext

from evidence_graph.assessment import GateStatus, worst
from evidence_graph.binding import BINDINGS
from evidence_graph.evidence_text import (
    load_coverage,
    parse_checkpoint,
    parse_review,
    read_verified,
)
from evidence_graph.model import (
    CANDIDATE_MANIFEST,
    CHECKPOINT_RECORD,
    REVIEW_ROUND,
    SPRINT,
    TASK,
    CandidateManifest,
    CheckpointRecord,
    ReviewRound,
    Sprint,
    Task,
)

__all__ = [
    "ASSESS_TASK",
    "INVOKE_PERMISSION",
    "AssessTask",
]

ASSESS_TASK = DefinitionKey("evidence_graph.assess_task", "1.0.0")
INVOKE_PERMISSION = "evidence_graph.assess_task.invoke"

_PAGE_SIZE = 100


def _ground(
    gate: str,
    status: GateStatus,
    detail: str,
    *,
    source_path: str = "",
    sha256: str = "",
    line: int | None = None,
    commit: str = "",
) -> dict[str, object]:
    return {
        "gate": gate,
        "status": status,
        "detail": detail,
        "source_path": source_path,
        "sha256": sha256,
        "line": line,
        "commit": commit,
    }


def _key_column(definition: DefinitionKey) -> str:
    return next(
        binding.key_column
        for binding in BINDINGS
        if DefinitionKey(binding.identity, binding.version) == definition
    )


def _query_all(
    ctx: FunctionContext, target: type, definition: DefinitionKey
) -> list[Mapping[str, object]]:
    rows: list[Mapping[str, object]] = []
    cursor: str | None = None
    while True:
        page = ctx.query(
            target, order=OrderBy(_key_column(definition)), cursor=cursor, limit=_PAGE_SIZE
        )
        rows.extend(row.values for row in page.rows)
        if page.next_cursor is None:
            return rows
        cursor = page.next_cursor


def _assess(ctx: FunctionContext, task_id: str, bundle_root: Path) -> dict[str, object]:
    grounds: list[dict[str, object]] = []
    gates: dict[str, GateStatus] = {}

    sprints = _query_all(ctx, Sprint, SPRINT)
    if len(sprints) != 1:
        grounds.append(
            _ground(
                "snapshot",
                "UNKNOWN",
                f"projection holds {len(sprints)} sprint rows; snapshot identity undetermined",
            )
        )
        return {
            "task_id": task_id,
            "route": "",
            "snapshot_id": "",
            "verdict": "UNKNOWN",
            "authorized_round": None,
            "gates": {"snapshot": "UNKNOWN"},
            "grounds": grounds,
        }
    snapshot_id = str(sprints[0]["snapshot_id"])
    sprint_path = str(sprints[0]["source_path"])
    sprint_sha = str(sprints[0]["source_sha256"])
    coverage = load_coverage(bundle_root, snapshot_id)
    snapshot_status: GateStatus = "SUPPORTED" if coverage.available else "UNKNOWN"
    gates["snapshot"] = snapshot_status
    grounds.append(
        _ground(
            "snapshot",
            snapshot_status,
            (
                f"bundle manifest snapshot_id matches sprint snapshot {snapshot_id[:12]}"
                if coverage.available
                else "bundle manifest snapshot_id does not bind to the sprint snapshot"
            ),
            source_path=sprint_path,
            sha256=sprint_sha,
        )
    )

    tasks = [row for row in _query_all(ctx, Task, TASK) if str(row["task_id"]) == task_id]
    if not tasks:
        grounds.append(
            _ground(
                "identity",
                "UNKNOWN",
                "no task row for the requested task_id; candidate identity undetermined",
                source_path=sprint_path,
                sha256=sprint_sha,
            )
        )
        return {
            "task_id": task_id,
            "route": "",
            "snapshot_id": snapshot_id,
            "verdict": "UNKNOWN",
            "authorized_round": None,
            "gates": gates,
            "grounds": grounds,
        }
    task = tasks[0]
    route = str(task["route"])
    base: dict[str, object] = {
        "task_id": task_id,
        "route": route,
        "snapshot_id": snapshot_id,
        "authorized_round": None,
    }
    if route not in ("F", "L+R", "L"):
        grounds.append(
            _ground(
                "route",
                "UNKNOWN",
                f"task route {route!r} is not a known route; gate requirements undetermined",
                source_path=str(task["source_path"]),
                sha256=str(task["source_sha256"]),
            )
        )
        return {**base, "verdict": "UNKNOWN", "gates": gates, "grounds": grounds}

    full_route = route == "F"
    reviews = sorted(
        (
            row
            for row in _query_all(ctx, ReviewRound, REVIEW_ROUND)
            if str(row["task_id"]) == task_id
        ),
        key=lambda row: int(str(row["review_round"])),
    )
    candidates = sorted(
        (
            row
            for row in _query_all(ctx, CandidateManifest, CANDIDATE_MANIFEST)
            if str(row["task_id"]) == task_id
        ),
        key=lambda row: int(str(row["candidate_round"])),
    )
    all_checkpoints = _query_all(ctx, CheckpointRecord, CHECKPOINT_RECORD)
    checkpoints = sorted(
        (row for row in all_checkpoints if str(row["task_id"]) == task_id),
        key=lambda row: str(row["source_path"]),
    )
    task_checkpoints = [row for row in checkpoints if str(row["record_type"]) == "task-checkpoint"]
    sprint_close_rows = [
        row for row in all_checkpoints if str(row["record_type"]) != "task-checkpoint"
    ]

    # A present row whose exact coverage entry denies presence is a
    # demonstrable contradiction between the bundle manifest and the rows
    # projected from that same bundle.
    coverage_conflict = False
    if coverage.available:
        for row in [*reviews, *candidates, *checkpoints]:
            path = str(row["source_path"])
            entry_status = coverage.exact(path)
            if entry_status is not None and entry_status != "present":
                coverage_conflict = True
                grounds.append(
                    _ground(
                        "coverage",
                        "CONFLICT",
                        f"coverage entry for {path} says {entry_status} but a projection row exists",
                        source_path=path,
                        sha256=str(row["source_sha256"]),
                        line=coverage.line_for(path),
                    )
                )
    gates["coverage"] = (
        "CONFLICT" if coverage_conflict else "SUPPORTED" if coverage.available else "UNKNOWN"
    )

    # ---- review gate: verdicts, then authorized-round selection ----
    review_info: list[dict[str, object]] = []
    for row in reviews:
        verified = read_verified(bundle_root, str(row["source_path"]), str(row["source_sha256"]))
        verdict: str | None = None
        verdict_line: int | None = None
        cited_manifest: str | None = None
        if verified.text is not None:
            verdict, verdict_line, cited_manifest = parse_review(verified.text)
        review_info.append(
            {
                "round": int(str(row["review_round"])),
                "path": str(row["source_path"]),
                "sha256": str(row["source_sha256"]),
                "content_status": verified.content_status,
                "verdict": verdict,
                "line": verdict_line,
                "cited_manifest": cited_manifest,
            }
        )

    pass_rounds = [i["round"] for i in review_info if i["verdict"] == "PASS"]
    nonpass_rounds = [
        i["round"] for i in review_info if i["verdict"] in ("FAIL", "changes_requested")
    ]
    undetermined_rounds = [i["round"] for i in review_info if i["verdict"] is None]
    authorized: int | None = None
    if pass_rounds:
        candidate_round = max(pass_rounds)  # type: ignore[type-var]
        if not any(r > candidate_round for r in [*nonpass_rounds, *undetermined_rounds]):
            authorized = candidate_round

    if review_info:
        for info in review_info:
            if info["round"] == authorized:
                grounds.append(
                    _ground(
                        "review",
                        "SUPPORTED",
                        f"authorized PASS round {authorized}",
                        source_path=str(info["path"]),
                        sha256=str(info["sha256"]),
                        line=info["line"],  # type: ignore[arg-type]
                    )
                )
            elif info["verdict"] is None:
                grounds.append(
                    _ground(
                        "review",
                        "UNKNOWN",
                        f"review verdict undetermined (document {info['content_status']})",
                        source_path=str(info["path"]),
                        sha256=str(info["sha256"]),
                    )
                )
            else:
                grounds.append(
                    _ground(
                        "review",
                        "HISTORY",
                        f"round {info['round']} concluded {info['verdict']}; superseded history",
                        source_path=str(info["path"]),
                        sha256=str(info["sha256"]),
                        line=info["line"],  # type: ignore[arg-type]
                    )
                )
        blocking = [r for r in nonpass_rounds if not pass_rounds or r > max(pass_rounds)]
        if authorized is not None:
            review_status: GateStatus = "SUPPORTED"
        elif blocking and not any(r > max(blocking) for r in undetermined_rounds):
            review_status = "GAP"
            latest = max(blocking)
            grounds.append(
                _ground(
                    "review",
                    "GAP",
                    f"latest determined round {latest} is not PASS; gate recorded unmet",
                    source_path=str(next(i["path"] for i in review_info if i["round"] == latest)),
                    sha256=str(next(i["sha256"] for i in review_info if i["round"] == latest)),
                )
            )
        else:
            review_status = "UNKNOWN"
    else:
        stem_hit = coverage.matching(f"{task_id}-R") if coverage.available else None
        if stem_hit is not None and stem_hit[1] == "confirmed-missing":
            review_status = "GAP"
            grounds.append(
                _ground(
                    "review",
                    "GAP",
                    "no review rows and coverage confirms the review scope was checked missing",
                    source_path=stem_hit[0],
                    line=coverage.line_for(stem_hit[0]),
                )
            )
        elif stem_hit is not None and stem_hit[1] == "present":
            review_status = "CONFLICT"
            grounds.append(
                _ground(
                    "review",
                    "CONFLICT",
                    "coverage says a review document is present but no review row exists",
                    source_path=stem_hit[0],
                    line=coverage.line_for(stem_hit[0]),
                )
            )
        else:
            review_status = "UNKNOWN"
            detail = (
                f"coverage for the review scope is {stem_hit[1]}"
                if stem_hit
                else "no review rows and no coverage entry addresses the review scope"
            )
            grounds.append(
                _ground(
                    "review",
                    "UNKNOWN",
                    detail,
                    source_path=stem_hit[0] if stem_hit else "",
                    line=coverage.line_for(stem_hit[0]) if stem_hit else None,
                )
            )
    gates["review"] = review_status
    base["authorized_round"] = authorized

    authorized_review = (
        next((i for i in review_info if i["round"] == authorized), None)
        if authorized is not None
        else None
    )

    # ---- candidate manifest gate ----
    candidate_gate_status: GateStatus
    candidate_snapshot_sha: str | None = None
    candidate_path: str | None = None
    if not full_route:
        candidate_gate_status = "NOT_APPLICABLE"
        note = f"route {route} requires no candidate manifest"
        if candidates:
            note += f"; {len(candidates)} manifest row(s) present but not gate-required"
        grounds.append(
            _ground(
                "manifest",
                "NOT_APPLICABLE",
                note,
                source_path=str(task["source_path"]),
                sha256=str(task["source_sha256"]),
            )
        )
    elif authorized is None:
        candidate_gate_status = review_status if review_status != "SUPPORTED" else "UNKNOWN"
        grounds.append(
            _ground(
                "manifest",
                candidate_gate_status,
                "no authorized round; a candidate manifest cannot be matched to a round",
            )
        )
    else:
        at_round = [row for row in candidates if int(str(row["candidate_round"])) == authorized]
        if len(at_round) > 1:
            candidate_gate_status = "UNKNOWN"
            grounds.append(
                _ground(
                    "manifest",
                    "UNKNOWN",
                    f"{len(at_round)} candidate manifest rows claim authorized round {authorized}",
                )
            )
        elif not at_round:
            expected = ""
            if authorized_review is not None and str(authorized_review["path"]).endswith(".md"):
                expected = str(authorized_review["path"])[: -len(".md")] + ".manifest.json"
            cov_status = coverage.for_path(expected) if expected else None
            if cov_status == "confirmed-missing":
                candidate_gate_status = "GAP"
                detail = (
                    "no candidate manifest row for the authorized round; coverage confirms missing"
                )
            elif cov_status == "present":
                candidate_gate_status = "CONFLICT"
                detail = "coverage says the candidate manifest is present but no row exists"
            else:
                candidate_gate_status = "UNKNOWN"
                detail = "no candidate manifest row for the authorized round and coverage is undetermined"
            grounds.append(
                _ground(
                    "manifest",
                    candidate_gate_status,
                    detail,
                    source_path=expected,
                    line=coverage.line_for(expected) if expected else None,
                )
            )
        else:
            row = at_round[0]
            candidate_path = str(row["source_path"])
            verified = read_verified(bundle_root, candidate_path, str(row["source_sha256"]))
            parsed_sha: str | None = None
            sha_line: int | None = None
            manifest_task: object = None
            if verified.text is not None:
                try:
                    payload = json.loads(verified.text)
                except json.JSONDecodeError:
                    payload = None
                if isinstance(payload, Mapping):
                    manifest_task = payload.get("task_id")
                    raw_sha = payload.get("snapshot_sha256")
                    if isinstance(raw_sha, str):
                        parsed_sha = raw_sha
                        for number, text_line in enumerate(verified.text.splitlines(), start=1):
                            if '"snapshot_sha256"' in text_line:
                                sha_line = number
                                break
            if verified.content_status != "ok":
                candidate_gate_status = "UNKNOWN"
                detail = f"candidate manifest content is {verified.content_status}"
            elif manifest_task != task_id:
                candidate_gate_status = "CONFLICT"
                detail = f"candidate manifest names task {manifest_task!r}, not {task_id!r}"
            elif parsed_sha is None:
                candidate_gate_status = "UNKNOWN"
                detail = "candidate manifest carries no snapshot_sha256"
            else:
                candidate_snapshot_sha = parsed_sha
                candidate_gate_status = "SUPPORTED"
                detail = "candidate manifest for the authorized round; snapshot_sha256 bound"
            cited = authorized_review["cited_manifest"] if authorized_review else None
            if (
                candidate_gate_status == "SUPPORTED"
                and isinstance(cited, str)
                and cited != candidate_path
            ):
                candidate_gate_status = "CONFLICT"
                detail = f"authorized review cites manifest {cited}, not {candidate_path}"
            grounds.append(
                _ground(
                    "manifest",
                    candidate_gate_status,
                    detail,
                    source_path=candidate_path,
                    sha256=str(row["source_sha256"]),
                    line=sha_line,
                )
            )
    gates["manifest"] = candidate_gate_status

    # ---- checkpoint gate ----
    checkpoint_gate_status: GateStatus
    if not full_route:
        checkpoint_gate_status = "NOT_APPLICABLE"
        detail = f"route {route} requires no per-task checkpoint"
        if sprint_close_rows:
            names = ", ".join(str(row["source_path"]) for row in sprint_close_rows)
            detail += (
                f"; non-task checkpoint record(s) [{names}] are a distinct identity, "
                "never a task checkpoint substitute"
            )
        grounds.append(
            _ground(
                "checkpoint",
                "NOT_APPLICABLE",
                detail,
                source_path=str(task["source_path"]),
                sha256=str(task["source_sha256"]),
            )
        )
    elif authorized is None:
        checkpoint_gate_status = review_status if review_status != "SUPPORTED" else "UNKNOWN"
        grounds.append(
            _ground(
                "checkpoint",
                checkpoint_gate_status,
                "no authorized round; a checkpoint cannot be matched to a candidate",
            )
        )
    elif not task_checkpoints:
        stem_hit = coverage.matching(f"{task_id}-C") if coverage.available else None
        if stem_hit is not None and stem_hit[1] == "confirmed-missing":
            checkpoint_gate_status = "GAP"
            detail = (
                "no checkpoint row and coverage confirms the checkpoint scope was checked missing"
            )
        elif stem_hit is not None and stem_hit[1] == "present":
            checkpoint_gate_status = "CONFLICT"
            detail = "coverage says a checkpoint document is present but no row exists"
        else:
            checkpoint_gate_status = "UNKNOWN"
            detail = (
                f"no checkpoint row; coverage for the checkpoint scope is {stem_hit[1]}"
                if stem_hit
                else "no checkpoint row and coverage is undetermined"
            )
        grounds.append(
            _ground(
                "checkpoint",
                checkpoint_gate_status,
                detail,
                source_path=stem_hit[0] if stem_hit else "",
                line=coverage.line_for(stem_hit[0]) if stem_hit else None,
            )
        )
    else:
        checkpoint_gate_status = "UNKNOWN"
        saw_mismatch = False
        for row in task_checkpoints:
            path = str(row["source_path"])
            row_sha = str(row["source_sha256"])
            verified = read_verified(bundle_root, path, row_sha)
            if verified.text is None:
                grounds.append(
                    _ground(
                        "checkpoint",
                        "UNKNOWN",
                        f"checkpoint document is {verified.content_status}",
                        source_path=path,
                        sha256=row_sha,
                    )
                )
                continue
            cited_sha, sha_line, cited_manifest, cited_review, commit = parse_checkpoint(
                verified.text
            )
            if (
                cited_sha is None
                or cited_manifest is None
                or cited_review is None
                or "`checkpointed`" not in verified.text
            ):
                grounds.append(
                    _ground(
                        "checkpoint",
                        "UNKNOWN",
                        "checkpoint record does not fully cite its review, manifest and status",
                        source_path=path,
                        sha256=row_sha,
                    )
                )
                continue
            mismatches: list[str] = []
            if authorized_review is not None and cited_review != authorized_review["path"]:
                mismatches.append(
                    f"cites review {cited_review}, not authorized {authorized_review['path']}"
                )
            if candidate_path is not None and cited_manifest != candidate_path:
                mismatches.append(
                    f"cites manifest {cited_manifest}, not candidate {candidate_path}"
                )
            if candidate_snapshot_sha is not None and cited_sha != candidate_snapshot_sha:
                mismatches.append("cites a manifest snapshot_sha256 for another candidate")
            if not mismatches and candidate_snapshot_sha is not None:
                checkpoint_gate_status = "SUPPORTED"
                grounds.append(
                    _ground(
                        "checkpoint",
                        "SUPPORTED",
                        "checkpoint cites the authorized review and candidate manifest",
                        source_path=path,
                        sha256=row_sha,
                        line=sha_line,
                        commit=commit or "",
                    )
                )
            elif mismatches:
                saw_mismatch = True
                grounds.append(
                    _ground(
                        "checkpoint",
                        "CONFLICT",
                        "checkpoint candidate mismatch: " + "; ".join(mismatches),
                        source_path=path,
                        sha256=row_sha,
                        line=sha_line,
                        commit=commit or "",
                    )
                )
            else:
                grounds.append(
                    _ground(
                        "checkpoint",
                        "UNKNOWN",
                        "checkpoint citations parse, but no candidate identity is determined to match",
                        source_path=path,
                        sha256=row_sha,
                        line=sha_line,
                        commit=commit or "",
                    )
                )
        if checkpoint_gate_status != "SUPPORTED" and saw_mismatch:
            checkpoint_gate_status = "CONFLICT"
    gates["checkpoint"] = checkpoint_gate_status

    required = [review_status]
    if full_route:
        required.extend([candidate_gate_status, checkpoint_gate_status])
    if coverage_conflict:
        required.append("CONFLICT")
    verdict = worst(required)
    if verdict == "SUPPORTED" and not coverage.available:
        verdict = "UNKNOWN"
    return {**base, "verdict": verdict, "gates": gates, "grounds": grounds}


class AssessTask(Function):
    """Read-only evidence assessment for one task over the typed projection."""

    identity = ASSESS_TASK.identity
    version = ASSESS_TASK.version
    permission = INVOKE_PERMISSION
    reads = (Sprint, Task, ReviewRound, CandidateManifest, CheckpointRecord)
    result = str
    task_id: str
    bundle_root: str

    def handler(self, ctx: FunctionContext, task_id: str, bundle_root: str) -> str:
        payload = _assess(ctx, task_id, Path(bundle_root))
        return json.dumps(payload, sort_keys=True, separators=(",", ":"))


class _AssessmentModule(Module):
    identity = "evidence_graph.assessment"
    version = "1.0.0"
    exports = (AssessTask,)
