"""Command-line entry point stub for the evidence graph consumer."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from evidence_graph import __version__


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for the ``evidence-graph`` command."""
    parser = argparse.ArgumentParser(prog="evidence-graph", description=__doc__)
    parser.add_argument("--version", action="store_true", help="print the version and exit")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command-line entry point; returns the process exit code."""
    args = build_parser().parse_args(argv)
    if args.version:
        print(__version__)
        return 0
    print("evidence-graph: command not yet implemented.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
