"""Evidence-assessment Function cases over the real bundle and variants.

Expectations are derived from the projection itself (typed reads as the
oracle) and from the bundle documents audited at their cited lines, never
from the assessment output. Variant cases mutate copies under tmp_path:
a missing checkpoint confirmed by coverage, partial coverage, a checkpoint
citing another candidate, a stale PASS whose candidate is gone, and a
superseded first round whose later PASS round is absent.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sqlite3
from pathlib import Path

from evidence_graph.assessment import assess_sprint, assess_task
from evidence_graph.binding import bind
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

REPO_ROOT = Path(__file__).resolve().parents[1]
DATABASE = REPO_ROOT / "data" / "projection.db"
BUNDLE = REPO_ROOT / "evidence_bundle"


def _rows(definition, target):  # type: ignore[no-untyped-def]
    wiring = bind(DATABASE)
    return [dict(row.values) for row in wiring.read_all(definition, target).rows]


def _tasks_by_id():  # type: ignore[no-untyped-def]
    return {str(row["task_id"]): row for row in _rows(TASK, Task)}


def _reviews_for(task_id: str) -> list[dict[str, object]]:
    rows = [r for r in _rows(REVIEW_ROUND, ReviewRound) if r["task_id"] == task_id]
    return sorted(rows, key=lambda r: int(str(r["review_round"])))


def _candidates_for(task_id: str) -> list[dict[str, object]]:
    return [r for r in _rows(CANDIDATE_MANIFEST, CandidateManifest) if r["task_id"] == task_id]


def _task_checkpoints_for(task_id: str) -> list[dict[str, object]]:
    return [
        r
        for r in _rows(CHECKPOINT_RECORD, CheckpointRecord)
        if r["task_id"] == task_id and r["record_type"] == "task-checkpoint"
    ]


def _bundle_text(relative_path: str) -> str:
    return (BUNDLE / "documents" / relative_path).read_text(encoding="utf-8")


def _copy_inputs(tmp_path: Path) -> tuple[Path, Path]:
    bundle = tmp_path / "evidence_bundle"
    shutil.copytree(BUNDLE, bundle)
    database = tmp_path / "projection.db"
    shutil.copy2(DATABASE, database)
    return bundle, database


def _set_coverage(bundle: Path, scope: str, status: str) -> None:
    manifest_path = bundle / "manifest.json"
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    for entry in payload["coverage"]:
        if entry["scope"] == scope:
            entry["status"] = status
            break
    else:  # pragma: no cover - guards the fixture shape
        raise AssertionError(f"no coverage entry for {scope}")
    manifest_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _delete_row(database: Path, table: str, column: str, value: object) -> None:
    connection = sqlite3.connect(database)
    try:
        connection.execute(f"DELETE FROM {table} WHERE {column} = ?", (value,))
        connection.commit()
    finally:
        connection.close()


def _first_full_task() -> str:
    tasks = _tasks_by_id()
    return min(task_id for task_id, row in tasks.items() if row["route"] == "F")


def _multi_round_task() -> str:
    return min(task_id for task_id in _tasks_by_id() if len(_reviews_for(task_id)) == 2)


def test_real_sprint_all_supported_with_traceable_grounds() -> None:
    sprint_row = _rows(SPRINT, Sprint)[0]
    result = assess_sprint(DATABASE, BUNDLE)

    assert result.snapshot_id == sprint_row["snapshot_id"]
    assert result.verdict == "SUPPORTED"
    assert result.counts["SUPPORTED"] == len(result.assessments) == 6
    assert result.counts["GAP"] == result.counts["CONFLICT"] == result.counts["UNKNOWN"] == 0

    for assessment in result.assessments:
        assert assessment.verdict == "SUPPORTED"
        assert assessment.authorized_round is not None
        for ground in assessment.grounds:
            if ground.source_path and ground.sha256 and not ground.source_path.endswith(".md"):
                continue
            if ground.sha256 and ground.source_path.endswith((".md", ".json")):
                data = (BUNDLE / "documents" / ground.source_path).read_bytes()
                assert hashlib.sha256(data).hexdigest() == ground.sha256

        reviews = _reviews_for(assessment.task_id)
        authorized = reviews[assessment.authorized_round - 1]
        assert authorized["review_round"] == assessment.authorized_round
        review_ground = next(
            g for g in assessment.grounds if g.gate == "review" and g.status == "SUPPORTED"
        )
        assert review_ground.source_path == authorized["source_path"]
        assert review_ground.sha256 == authorized["source_sha256"]
        review_lines = _bundle_text(str(review_ground.source_path)).splitlines()
        assert review_ground.line is not None
        assert "PASS" in review_lines[review_ground.line - 1]

        if assessment.route == "F":
            manifest = next(
                r
                for r in _candidates_for(assessment.task_id)
                if r["candidate_round"] == assessment.authorized_round
            )
            manifest_ground = next(g for g in assessment.grounds if g.gate == "manifest")
            assert manifest_ground.status == "SUPPORTED"
            assert manifest_ground.source_path == manifest["source_path"]
            manifest_lines = _bundle_text(str(manifest_ground.source_path)).splitlines()
            assert manifest_ground.line is not None
            assert '"snapshot_sha256"' in manifest_lines[manifest_ground.line - 1]

            checkpoint = _task_checkpoints_for(assessment.task_id)[0]
            checkpoint_ground = next(g for g in assessment.grounds if g.gate == "checkpoint")
            assert checkpoint_ground.status == "SUPPORTED"
            assert checkpoint_ground.source_path == checkpoint["source_path"]
            expected_commit = re.search(
                r"commit `([0-9a-f]{40})`",
                _bundle_text(str(checkpoint["source_path"])),
            )
            assert expected_commit is not None
            assert checkpoint_ground.commit == expected_commit.group(1)


def test_multi_round_light_task_uses_authorized_pass_round_not_highest_only() -> None:
    task_id = _multi_round_task()
    reviews = _reviews_for(task_id)
    assert _candidates_for(task_id) == []
    assert _task_checkpoints_for(task_id) == []

    assessment = assess_task(DATABASE, BUNDLE, task_id)

    assert assessment.verdict == "SUPPORTED"
    assert assessment.authorized_round == reviews[-1]["review_round"] == 2
    assert assessment.gates["manifest"] == "NOT_APPLICABLE"
    assert assessment.gates["checkpoint"] == "NOT_APPLICABLE"
    first = next(g for g in assessment.grounds if g.source_path == reviews[0]["source_path"])
    assert first.status == "HISTORY"
    assert "changes_requested" in first.detail
    second = next(g for g in assessment.grounds if g.source_path == reviews[-1]["source_path"])
    assert second.status == "SUPPORTED"
    close_rows = [
        r
        for r in _rows(CHECKPOINT_RECORD, CheckpointRecord)
        if r["record_type"] != "task-checkpoint"
    ]
    checkpoint_ground = next(g for g in assessment.grounds if g.gate == "checkpoint")
    assert "distinct identity" in checkpoint_ground.detail
    for row in close_rows:
        assert str(row["source_path"]) in checkpoint_ground.detail


def test_earlier_pass_superseded_by_later_nonpass_is_not_authorized(
    tmp_path: Path,
) -> None:
    task_id = _multi_round_task()
    reviews = _reviews_for(task_id)
    bundle, database = _copy_inputs(tmp_path)

    def swap_verdict(path: Path, pattern: str, replacement: str) -> str:
        text = path.read_text(encoding="utf-8")
        swapped, replacements = re.subn(pattern, replacement, text, count=1, flags=re.MULTILINE)
        assert replacements == 1
        path.write_bytes(swapped.encode())
        return swapped

    documents: list[tuple[dict[str, object], str]] = []
    first = bundle / "documents" / str(reviews[0]["source_path"])
    documents.append(
        (
            reviews[0],
            swap_verdict(first, r"\*\*changes_requested\*\*", "**PASS**"),
        )
    )
    second = bundle / "documents" / str(reviews[1]["source_path"])
    documents.append(
        (
            reviews[1],
            swap_verdict(
                second,
                r"^## Verdict\s*\*\*PASS\*\*",
                "## Verdict\n\n**changes_requested**",
            ),
        )
    )
    connection = sqlite3.connect(database)
    try:
        for row, content in documents:
            new_sha = hashlib.sha256(content.encode()).hexdigest()
            for table in ("review_round", "document_record"):
                connection.execute(
                    f"UPDATE {table} SET source_sha256 = ? WHERE source_path = ?",
                    (new_sha, row["source_path"]),
                )
        connection.commit()
    finally:
        connection.close()

    assessment = assess_task(database, bundle, task_id)

    # Round 1 now reads PASS and round 2 changes_requested: neither
    # highest-round-only nor any-PASS selection may authorize round 1.
    assert assessment.authorized_round is None
    assert assessment.gates["review"] == "GAP"
    assert assessment.verdict == "GAP"
    first_ground = next(g for g in assessment.grounds if g.source_path == reviews[0]["source_path"])
    assert first_ground.status == "HISTORY"
    assert "concluded PASS" in first_ground.detail
    assert any(
        g.gate == "review" and g.status == "GAP" and g.source_path == reviews[1]["source_path"]
        for g in assessment.grounds
    )


def test_missing_checkpoint_confirmed_by_coverage_is_gap(tmp_path: Path) -> None:
    task_id = _first_full_task()
    checkpoint = _task_checkpoints_for(task_id)[0]
    bundle, database = _copy_inputs(tmp_path)
    (bundle / "documents" / str(checkpoint["source_path"])).unlink()
    _delete_row(database, "checkpoint_record", "source_path", checkpoint["source_path"])
    _set_coverage(bundle, str(checkpoint["source_path"]), "confirmed-missing")

    assessment = assess_task(database, bundle, task_id)

    assert assessment.verdict == "GAP"
    assert assessment.gates["review"] == "SUPPORTED"
    assert assessment.gates["manifest"] == "SUPPORTED"
    assert assessment.gates["checkpoint"] == "GAP"


def test_partial_checkpoint_coverage_is_unknown(tmp_path: Path) -> None:
    task_id = _first_full_task()
    checkpoint = _task_checkpoints_for(task_id)[0]
    bundle, database = _copy_inputs(tmp_path)
    (bundle / "documents" / str(checkpoint["source_path"])).unlink()
    _delete_row(database, "checkpoint_record", "source_path", checkpoint["source_path"])
    _set_coverage(bundle, str(checkpoint["source_path"]), "partial")

    assessment = assess_task(database, bundle, task_id)

    assert assessment.verdict == "UNKNOWN"
    assert assessment.gates["checkpoint"] == "UNKNOWN"


def test_checkpoint_citing_another_candidate_is_conflict(tmp_path: Path) -> None:
    task_id = _first_full_task()
    checkpoint = _task_checkpoints_for(task_id)[0]
    bundle, database = _copy_inputs(tmp_path)
    document = bundle / "documents" / str(checkpoint["source_path"])
    text = document.read_text(encoding="utf-8")
    tampered, replacements = re.subn(
        r"snapshot_sha256=([0-9a-f]{64})", "snapshot_sha256=" + "0" * 64, text, count=1
    )
    assert replacements == 1
    document.write_bytes(tampered.encode())
    tampered_sha = hashlib.sha256(tampered.encode()).hexdigest()
    connection = sqlite3.connect(database)
    try:
        for table in ("checkpoint_record", "document_record"):
            connection.execute(
                f"UPDATE {table} SET source_sha256 = ? WHERE source_path = ?",
                (tampered_sha, checkpoint["source_path"]),
            )
        connection.commit()
    finally:
        connection.close()

    assessment = assess_task(database, bundle, task_id)

    assert assessment.verdict == "CONFLICT"
    assert assessment.gates["checkpoint"] == "CONFLICT"


def test_stale_pass_without_current_candidate_is_gap(tmp_path: Path) -> None:
    task_id = _first_full_task()
    manifest = _candidates_for(task_id)[0]
    bundle, database = _copy_inputs(tmp_path)
    (bundle / "documents" / str(manifest["source_path"])).unlink()
    _delete_row(database, "candidate_manifest", "source_path", manifest["source_path"])
    _set_coverage(bundle, str(manifest["source_path"]), "confirmed-missing")

    assessment = assess_task(database, bundle, task_id)

    # The PASS round is real but its candidate evidence is gone: the stale
    # PASS must not carry the task to SUPPORTED.
    assert assessment.gates["review"] == "SUPPORTED"
    assert assessment.gates["manifest"] == "GAP"
    assert assessment.verdict == "GAP"


def test_superseded_task_without_pass_round_is_gap(tmp_path: Path) -> None:
    task_id = _multi_round_task()
    last_review = _reviews_for(task_id)[-1]
    bundle, database = _copy_inputs(tmp_path)
    (bundle / "documents" / str(last_review["source_path"])).unlink()
    _delete_row(database, "review_round", "source_path", last_review["source_path"])
    _set_coverage(bundle, str(last_review["source_path"]), "confirmed-missing")

    assessment = assess_task(database, bundle, task_id)

    assert assessment.authorized_round is None
    assert assessment.gates["review"] == "GAP"
    assert assessment.verdict == "GAP"


def test_unknown_task_is_unknown() -> None:
    assessment = assess_task(DATABASE, BUNDLE, "missing-task")

    assert assessment.verdict == "UNKNOWN"
    assert assessment.authorized_round is None
    assert assessment.gates["snapshot"] == "SUPPORTED"
    assert any(g.gate == "identity" and g.status == "UNKNOWN" for g in assessment.grounds)


def test_assessment_leaves_real_sources_untouched() -> None:
    def digest(path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    watched = [DATABASE, BUNDLE / "manifest.json"]
    watched += sorted((BUNDLE / "documents").rglob("*"))
    before = {path: digest(path) for path in watched if path.is_file()}

    assess_sprint(DATABASE, BUNDLE)

    assert {path: digest(path) for path in watched if path.is_file()} == before
