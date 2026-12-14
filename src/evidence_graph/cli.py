"""Command-line entry point for the evidence graph consumer."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from evidence_graph import __version__
from evidence_graph.projection import ProjectionError, build_projection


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
    print("evidence-graph: command not yet implemented.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
