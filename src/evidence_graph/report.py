"""Deterministic rendering of assessment Function results as reports.

The renderer copies verdicts, gate statuses and grounds verbatim from an
``Assessment`` or ``SprintAssessment`` produced by the read-only assessment
Function. It computes no conclusion of its own: no verdict is derived,
upgraded or hidden here, in SQL, or in the CLI. The only presentation
choices are fixed ordering (Function order for claims and tasks, sorted
gate names, a fixed counts order), bundle-relative citations, and a
status-worded note saying what a claim lacking support is missing.

Rendered bytes depend only on the assessment values: UTF-8 text with LF
line endings, no timestamps, no absolute or machine-specific paths, and
no input file order beyond the Function result itself. Re-running a
report over the same snapshot therefore yields identical content.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from evidence_graph.assessment import (
    Assessment,
    AssessmentError,
    SprintAssessment,
    assess_sprint,
    assess_task,
)
from evidence_graph.binding import BindingRefused
from evidence_graph.bundle import BundleError

__all__ = [
    "REPORT_ERRORS",
    "render_sprint_report",
    "render_task_report",
    "write_sprint_report",
    "write_task_report",
]

_VERDICT_ORDER = ("SUPPORTED", "GAP", "CONFLICT", "UNKNOWN")
_NONE = "(none recorded)"

_MISSING_BY_STATUS = {
    "SUPPORTED": "none recorded for this claim",
    "GAP": "required evidence recorded missing or unmet; see reason",
    "CONFLICT": "a reconciling determination between the cited sources; see reason",
    "UNKNOWN": "a determination from coverage, identity or content; see reason",
    "NOT_APPLICABLE": "not required under the recorded route",
    "HISTORY": "superseded round retained as history; it supplies no authorized claim",
}

_READING_GUIDE = (
    "How to read: SUPPORTED means the Function ground records the required "
    "evidence; GAP means coverage confirms the scope was checked but the "
    "evidence is missing or recorded unmet; CONFLICT means hash-verified "
    "sources demonstrably disagree; UNKNOWN means coverage, identity or "
    "content is undetermined, so no conclusion is recorded. "
    "NOT_APPLICABLE gates are not required by the route, and HISTORY "
    "grounds are superseded rounds kept for chronology."
)

_SCOPE_NOTE = (
    "Scope: this report renders one assessment Function result over the "
    "offline bundle snapshot named above. It reads no live checkout, Git "
    "state, network or clock, edits no source, and creates no review, "
    "checkpoint, approval or completion decision; it only explains the "
    "Function verdicts and grounds it copies."
)


def _present(value: str) -> str:
    return value if value else _NONE


def _round(assessment: Assessment) -> str:
    if assessment.authorized_round is None:
        return _NONE
    return str(assessment.authorized_round)


def _citation(source_path: str, sha256: str, line: int | None, commit: str) -> str:
    """Format one ground citation as an openable bundle-relative reference.

    The format is ``documents/<source_path>[:<line>]`` followed, when the
    Function recorded them, by ``(sha256=<hex>)``, ``commit=<hex>``, or both
    separated by ``; ``. ``source_path`` is bundle-relative, so prepending
    ``documents/`` names the file inside the bundle the reader was given.
    """
    if not source_path:
        location = _NONE
    else:
        location = f"documents/{source_path}"
        if line is not None:
            location = f"{location}:{line}"
    details = []
    if sha256:
        details.append(f"sha256={sha256}")
    if commit:
        details.append(f"commit={commit}")
    if details:
        return f"{location} ({'; '.join(details)})"
    return location


def _task_lines(assessment: Assessment) -> list[str]:
    coverage = _present(assessment.gates.get("coverage", ""))
    lines = [
        f"- route: {_present(assessment.route)}",
        f"- verdict: {assessment.verdict}",
        f"- authorized round: {_round(assessment)}",
        f"- snapshot: {_present(assessment.snapshot_id)}",
        f"- coverage: {coverage}",
        "",
        "Gates:",
    ]
    if assessment.gates:
        lines.extend(f"- {gate}: {assessment.gates[gate]}" for gate in sorted(assessment.gates))
    else:
        lines.append(f"- {_NONE}")
    lines.extend(["", "Claims:"])
    if assessment.grounds:
        for index, ground in enumerate(assessment.grounds, start=1):
            lines.extend(
                [
                    f"{index}. gate={ground.gate} status={ground.status}",
                    f"   - route: {_present(assessment.route)}",
                    f"   - round: authorized={_round(assessment)}",
                    f"   - snapshot: {_present(assessment.snapshot_id)}",
                    f"   - coverage: {coverage}",
                    "   - citation: "
                    + _citation(ground.source_path, ground.sha256, ground.line, ground.commit),
                    f"   - reason: {ground.detail}",
                    f"   - missing: {_MISSING_BY_STATUS.get(ground.status, 'see reason')}",
                ]
            )
    else:
        lines.append(f"- {_NONE}")
    return lines


def render_task_report(assessment: Assessment) -> str:
    """Render one task assessment exactly as the Function recorded it."""
    lines = [
        f"# Evidence report - task {assessment.task_id}",
        "",
        *_task_lines(assessment),
        "",
        _READING_GUIDE,
        "",
        _SCOPE_NOTE,
    ]
    return "\n".join(lines) + "\n"


def render_sprint_report(report: SprintAssessment) -> str:
    """Render a sprint assessment, preserving every per-task claim and count."""
    counts = " ".join(f"{verdict}={report.counts.get(verdict, 0)}" for verdict in _VERDICT_ORDER)
    lines = [
        "# Evidence report - sprint",
        "",
        f"- snapshot: {_present(report.snapshot_id)}",
        f"- verdict: {report.verdict}",
        f"- counts: {counts}",
        "",
    ]
    for assessment in report.assessments:
        lines.append(f"## Task {assessment.task_id}")
        lines.append("")
        lines.extend(_task_lines(assessment))
        lines.append("")
    lines.extend([_READING_GUIDE, "", _SCOPE_NOTE])
    return "\n".join(lines) + "\n"


def _write_report(output: Path, content: str) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(content.encode("utf-8"))


def write_task_report(database: Path, bundle_root: Path, task_id: str, output: Path) -> Assessment:
    """Assess one task through the Function and write its rendered report."""
    assessment = assess_task(database, bundle_root, task_id)
    _write_report(output, render_task_report(assessment))
    return assessment


def write_sprint_report(database: Path, bundle_root: Path, output: Path) -> SprintAssessment:
    """Assess the sprint through the Function and write its rendered report."""
    report = assess_sprint(database, bundle_root)
    _write_report(output, render_sprint_report(report))
    return report


REPORT_ERRORS = (AssessmentError, BindingRefused, BundleError, OSError, sqlite3.DatabaseError)
