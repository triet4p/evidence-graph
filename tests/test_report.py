"""Report rendering, citation and rerun-identity cases.

Synthetic assessments pin the rendering contract: verdicts and grounds are
copied from the Function result verbatim (never recomputed), gates render in
sorted order, and citations name bundle-relative documents the reader can
open. The integration case rebuilds the projection from the real bundle at
two locations and requires byte-identical task and sprint reports whose
citations resolve inside the bundle that was supplied.
"""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

import pytest

from evidence_graph.assessment import (
    Assessment,
    Ground,
    SprintAssessment,
    assess_task,
)
from evidence_graph.binding import bind
from evidence_graph.cli import main
from evidence_graph.model import REVIEW_ROUND, TASK, ReviewRound, Task
from evidence_graph.projection import build_projection
from evidence_graph.report import render_sprint_report, render_task_report

REPO_ROOT = Path(__file__).resolve().parents[1]
DATABASE = REPO_ROOT / "data" / "projection.db"
BUNDLE = REPO_ROOT / "evidence_bundle"

_SHA_A = "a" * 64
_SHA_B = "b" * 64
_SHA_C = "c" * 64
_SHA_D = "d" * 64
_SHA_F = "f" * 64
_COMMIT = "e" * 40


def _synthetic_task() -> Assessment:
    return Assessment(
        task_id="TASK-X",
        route="F",
        snapshot_id=_SHA_A,
        verdict="CONFLICT",
        authorized_round=2,
        gates={
            "snapshot": "SUPPORTED",
            "checkpoint": "CONFLICT",
            "coverage": "SUPPORTED",
            "manifest": "GAP",
            "review": "SUPPORTED",
        },
        grounds=(
            Ground(
                gate="review",
                status="HISTORY",
                detail="round 1 concluded changes_requested; superseded history",
                source_path="artifacts/sprint-58/reviews/TASK-X-R1.md",
                sha256=_SHA_B,
                line=16,
            ),
            Ground(
                gate="manifest",
                status="GAP",
                detail="no candidate manifest row for the authorized round; coverage confirms missing",
                source_path="artifacts/sprint-58/reviews/TASK-X-R2.manifest.json",
                sha256=_SHA_C,
                line=51,
            ),
            Ground(
                gate="checkpoint",
                status="CONFLICT",
                detail="checkpoint cites a manifest snapshot_sha256 for another candidate",
                source_path="artifacts/sprint-58/checkpoints/TASK-X-C1.md",
                sha256=_SHA_D,
                line=10,
                commit=_COMMIT,
            ),
            Ground(
                gate="snapshot",
                status="SUPPORTED",
                detail="bundle manifest snapshot_id matches sprint snapshot",
                source_path="docs/sprint-plans/sprint-58.md",
                sha256=_SHA_F,
            ),
        ),
    )


def test_task_report_copies_function_verdict_grounds_and_citations() -> None:
    text = render_task_report(_synthetic_task())

    assert text.startswith("# Evidence report - task TASK-X\n")
    assert text.endswith("\n")
    assert "\r" not in text
    # The Function verdict is rendered verbatim, never upgraded or hidden.
    assert "- verdict: CONFLICT\n" in text
    assert "- route: F\n" in text
    assert "- authorized round: 2\n" in text
    assert f"- snapshot: {_SHA_A}\n" in text
    assert "- coverage: SUPPORTED\n" in text

    # Gate summary is in sorted order regardless of the mapping order.
    gate_lines = [
        "- checkpoint: CONFLICT\n",
        "- coverage: SUPPORTED\n",
        "- manifest: GAP\n",
        "- review: SUPPORTED\n",
        "- snapshot: SUPPORTED\n",
    ]
    gates_section = text.split("Gates:\n", 1)[1]
    positions = [gates_section.index(line) for line in gate_lines]
    assert positions == sorted(positions)

    # Every claim repeats route, round, snapshot and coverage, then gives
    # an openable citation, the Function reason, and what is missing.
    assert "1. gate=review status=HISTORY\n" in text
    assert f"documents/artifacts/sprint-58/reviews/TASK-X-R1.md:16 (sha256={_SHA_B})" in text
    assert "round 1 concluded changes_requested; superseded history" in text
    assert "superseded round retained as history" in text

    assert "2. gate=manifest status=GAP\n" in text
    assert f"TASK-X-R2.manifest.json:51 (sha256={_SHA_C})" in text
    assert "required evidence recorded missing or unmet; see reason" in text

    assert "3. gate=checkpoint status=CONFLICT\n" in text
    expected = (
        f"documents/artifacts/sprint-58/checkpoints/TASK-X-C1.md:10 "
        f"(sha256={_SHA_D}; commit={_COMMIT})"
    )
    assert expected in text

    # A ground with no line cites the file itself, still with its digest.
    assert f"documents/docs/sprint-plans/sprint-58.md (sha256={_SHA_F})" in text
    assert "none recorded for this claim" in text

    for fragment in (
        "   - route: F\n",
        "   - round: authorized=2\n",
        f"   - snapshot: {_SHA_A}\n",
        "   - coverage: SUPPORTED\n",
    ):
        assert text.count(fragment) == 4


def test_citation_without_source_or_digest_is_recorded_as_none() -> None:
    assessment = Assessment(
        task_id="TASK-Y",
        route="",
        snapshot_id="",
        verdict="UNKNOWN",
        authorized_round=None,
        gates={"snapshot": "UNKNOWN"},
        grounds=(
            Ground(
                gate="identity",
                status="UNKNOWN",
                detail="no task row for the requested task_id",
            ),
        ),
    )

    text = render_task_report(assessment)

    assert "- route: (none recorded)\n" in text
    assert "- authorized round: (none recorded)\n" in text
    assert "   - citation: (none recorded)\n" in text
    assert "   - reason: no task row for the requested task_id\n" in text
    assert "a determination from coverage, identity or content" in text


def _task(task_id: str, verdict: str) -> Assessment:
    return Assessment(
        task_id=task_id,
        route="L+R",
        snapshot_id=_SHA_A,
        verdict=verdict,  # type: ignore[arg-type]
        authorized_round=1,
        gates={"review": "SUPPORTED", "snapshot": "SUPPORTED", "coverage": "SUPPORTED"},
        grounds=(
            Ground(
                gate="review",
                status="SUPPORTED",
                detail="authorized PASS round 1",
                source_path="artifacts/sprint-58/reviews/x.md",
                sha256=_SHA_B,
                line=3,
            ),
        ),
    )


def test_sprint_report_preserves_counts_and_function_task_order() -> None:
    report = SprintAssessment(
        snapshot_id=_SHA_A,
        verdict="GAP",
        counts={"SUPPORTED": 1, "GAP": 1, "CONFLICT": 0, "UNKNOWN": 0},
        assessments=(_task("TASK-B", "GAP"), _task("TASK-A", "SUPPORTED")),
    )

    text = render_sprint_report(report)

    assert f"- snapshot: {_SHA_A}\n" in text
    assert "- verdict: GAP\n" in text
    assert "- counts: SUPPORTED=1 GAP=1 CONFLICT=0 UNKNOWN=0\n" in text
    assert text.index("## Task TASK-B") < text.index("## Task TASK-A")
    assert text.count("How to read:") == 1
    assert text.count("Scope: this report") == 1


def _typed_task_ids(database: Path) -> list[str]:
    wiring = bind(database)
    return sorted(str(row.values["task_id"]) for row in wiring.read_all(TASK, Task).rows)


def _multi_round_task(database: Path) -> str:
    wiring = bind(database)
    counts: dict[str, int] = {}
    for row in wiring.read_all(REVIEW_ROUND, ReviewRound).rows:
        owner = str(row.values["task_id"])
        counts[owner] = counts.get(owner, 0) + 1
    multi = sorted(task_id for task_id, count in counts.items() if count == 2)
    return multi[0] if multi else _typed_task_ids(database)[0]


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_cli_reports_rerun_identically_from_rebuilt_projections(
    tmp_path: Path,
) -> None:
    watched = [BUNDLE / "manifest.json"]
    watched += sorted(p for p in (BUNDLE / "documents").rglob("*") if p.is_file())
    before = {path: _digest(path) for path in watched}

    databases: list[Path] = []
    for relative in ("first", "second/nested"):
        database = tmp_path / relative / "projection.db"
        build = build_projection(BUNDLE, database)
        databases.append(database)
    assert _digest(databases[0]) == _digest(databases[1])
    snapshot_id = build.snapshot_id

    task_id = _multi_round_task(databases[0])
    oracle = assess_task(databases[0], BUNDLE, task_id)
    expected_task_order = _typed_task_ids(databases[0])

    task_reports: list[bytes] = []
    sprint_reports: list[bytes] = []
    for index, database in enumerate(databases):
        task_output = tmp_path / f"out{index}" / "task.md"
        sprint_output = tmp_path / f"out{index}" / "sprint.md"
        assert (
            main(
                [
                    "report-task",
                    "--database",
                    str(database),
                    "--bundle",
                    str(BUNDLE),
                    "--task",
                    task_id,
                    "--output",
                    str(task_output),
                ]
            )
            == 0
        )
        assert (
            main(
                [
                    "report-sprint",
                    "--database",
                    str(database),
                    "--bundle",
                    str(BUNDLE),
                    "--output",
                    str(sprint_output),
                ]
            )
            == 0
        )
        task_reports.append(task_output.read_bytes())
        sprint_reports.append(sprint_output.read_bytes())

    # Same bundle, same snapshot, different machine locations: identical bytes.
    assert task_reports[0] == task_reports[1]
    assert sprint_reports[0] == sprint_reports[1]
    task_text = task_reports[0].decode("utf-8")
    sprint_text = sprint_reports[0].decode("utf-8")
    assert f"snapshot: {snapshot_id}" in task_text
    assert f"snapshot: {snapshot_id}" in sprint_text
    for text in (task_text, sprint_text):
        assert str(tmp_path) not in text
        assert str(BUNDLE) not in text
        assert str(databases[0]) not in text
        assert "\r" not in text

    # Sprint task order follows the Function order over typed task rows.
    positions = [sprint_text.index(f"## Task {task}") for task in expected_task_order]
    assert positions == sorted(positions)

    # Every citation in the task report opens inside the supplied bundle at
    # the recorded line, with the recorded digest.
    for ground in oracle.grounds:
        if not ground.source_path:
            continue
        cited = f"documents/{ground.source_path}"
        assert cited in task_text
        target = BUNDLE / "documents" / ground.source_path
        assert target.is_file()
        if ground.sha256:
            assert _digest(target) == ground.sha256
        if ground.line is not None:
            assert f"{cited}:{ground.line}" in task_text
            assert ground.line <= len(target.read_text(encoding="utf-8").splitlines())

    # Reporting reads the supplied bundle and projections; it edits neither.
    assert {path: _digest(path) for path in watched} == before


def test_cli_report_task_to_stdout_renders_same_claims(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    database = tmp_path / "projection.db"
    shutil.copy2(DATABASE, database)
    task_id = _typed_task_ids(database)[0]

    assert (
        main(
            [
                "report-task",
                "--database",
                str(database),
                "--bundle",
                str(BUNDLE),
                "--task",
                task_id,
            ]
        )
        == 0
    )

    out = capsys.readouterr().out
    assert out.startswith(f"# Evidence report - task {task_id}\n")
    assert "verdict:" in out
    assert "   - citation: documents/" in out


def test_cli_report_with_missing_database_fails_without_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    output = tmp_path / "report.md"

    assert (
        main(
            [
                "report-task",
                "--database",
                str(tmp_path / "absent.db"),
                "--bundle",
                str(BUNDLE),
                "--task",
                "TASK-X",
                "--output",
                str(output),
            ]
        )
        == 1
    )

    assert "evidence-graph:" in capsys.readouterr().out
    assert not output.exists()
