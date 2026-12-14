"""Command-line entry point for the evidence graph consumer."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from evidence_graph import __version__
from evidence_graph.assessment import assess_sprint, assess_task
from evidence_graph.projection import ProjectionError, build_projection
from evidence_graph.report import (
    REPORT_ERRORS,
    render_sprint_report,
    render_task_report,
    write_sprint_report,
    write_task_report,
)


def _add_report_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--database", type=Path, required=True, help="SQLite projection file")
    parser.add_argument(
        "--bundle", type=Path, required=True, help="offline evidence bundle directory"
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="report file to write; omit to print the report to stdout",
    )


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for the ``evidence-graph`` command."""
    parser = argparse.ArgumentParser(prog="evidence-graph", description=__doc__)
    parser.add_argument("--version", action="store_true", help="print the version and exit")
    subparsers = parser.add_subparsers(dest="command")
    project = subparsers.add_parser(
        "build-projection",
        help="rebuild the SQLite projection from a closed evidence bundle",
    )
    project.add_argument("--bundle", type=Path, required=True, help="bundle directory")
    project.add_argument("--output", type=Path, required=True, help="SQLite output file")
    task = subparsers.add_parser(
        "report-task",
        help="render the per-task report from the assessment Function result",
    )
    _add_report_arguments(task)
    task.add_argument("--task", required=True, help="task identifier, e.g. TASK-01")
    sprint = subparsers.add_parser(
        "report-sprint",
        help="render the whole-sprint report from the assessment Function results",
    )
    _add_report_arguments(sprint)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command-line entry point; returns the process exit code."""
    args = build_parser().parse_args(argv)
    if args.version:
        print(__version__)
        return 0
    if args.command == "build-projection":
        try:
            report = build_projection(args.bundle, args.output)
        except ProjectionError as exc:
            print(f"evidence-graph: {exc}")
            return 1
        counts = ", ".join(f"{name}={count}" for name, count in report.row_counts.items())
        print(f"snapshot={report.snapshot_id} {counts}")
        return 0
    if args.command == "report-task":
        try:
            if args.output is None:
                sys.stdout.write(
                    render_task_report(assess_task(args.database, args.bundle, args.task))
                )
            else:
                assessment = write_task_report(args.database, args.bundle, args.task, args.output)
                print(
                    f"task={assessment.task_id} verdict={assessment.verdict} "
                    f"snapshot={assessment.snapshot_id}"
                )
        except REPORT_ERRORS as exc:
            print(f"evidence-graph: {exc}")
            return 1
        return 0
    if args.command == "report-sprint":
        try:
            if args.output is None:
                sys.stdout.write(render_sprint_report(assess_sprint(args.database, args.bundle)))
            else:
                report = write_sprint_report(args.database, args.bundle, args.output)
                counts = " ".join(
                    f"{name}={report.counts[name]}"
                    for name in ("SUPPORTED", "GAP", "CONFLICT", "UNKNOWN")
                    if name in report.counts
                )
                print(f"snapshot={report.snapshot_id} verdict={report.verdict} counts={counts}")
        except REPORT_ERRORS as exc:
            print(f"evidence-graph: {exc}")
            return 1
        return 0
    print("evidence-graph: command not yet implemented.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
