"""Projection tests, exercised against copies of the real bundle."""

from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path

import pytest

from evidence_graph.bundle import load_manifest, sha256_file
from evidence_graph.cli import main
from evidence_graph.projection import ProjectionError, build_projection

REPO_ROOT = Path(__file__).resolve().parents[1]
BUNDLE_DIR = REPO_ROOT / "evidence_bundle"

EXPECTED_ROW_COUNTS = {
    "bundle_snapshot": 1,
    "bundle_limitation": 5,
    "candidate_manifest": 5,
    "chain_entry": 7,
    "checkpoint_record": 4,
    "coverage_entry": 25,
    "document_record": 19,
    "review_round": 7,
    "sprint": 1,
    "task": 6,
}

FORBIDDEN_COLUMNS = {
    "status",
    "verdict",
    "outcome",
    "result",
    "decision",
    "state",
    "passed",
    "failed",
}

PROVENANCE_TABLES = (
    "document_record",
    "sprint",
    "task",
    "review_round",
    "candidate_manifest",
    "checkpoint_record",
)


def copy_bundle(tmp_path: Path) -> Path:
    copied = tmp_path / "bundle-copy"
    shutil.copytree(BUNDLE_DIR, copied)
    return copied


def connect(db_path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    return connection


def table_names(connection: sqlite3.Connection) -> list[str]:
    rows = connection.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
    ).fetchall()
    return sorted(row["name"] for row in rows)


def dump_rows(db_path: Path) -> dict[str, list[tuple[object, ...]]]:
    connection = connect(db_path)
    try:
        dumped: dict[str, list[tuple[object, ...]]] = {}
        for name in table_names(connection):
            rows = connection.execute(f'SELECT * FROM "{name}" ORDER BY rowid').fetchall()
            dumped[name] = [tuple(row) for row in rows]
        return dumped
    finally:
        connection.close()


def test_projection_row_counts_and_routes(tmp_path: Path) -> None:
    output = tmp_path / "projection.db"
    report = build_projection(BUNDLE_DIR, output)
    assert report.row_counts == EXPECTED_ROW_COUNTS
    assert report.snapshot_id == load_manifest(BUNDLE_DIR).snapshot_id

    connection = connect(output)
    try:
        routes = [
            row["route"] for row in connection.execute("SELECT route FROM task ORDER BY task_id")
        ]
        assert routes == ["F", "F", "F", "L+R", "L+R", "L+R"]
        assert connection.execute("SELECT COUNT(*) FROM sprint").fetchone()[0] == 1
        assert (
            connection.execute("SELECT snapshot_id FROM bundle_snapshot").fetchone()[0]
            == report.snapshot_id
        )
    finally:
        connection.close()


def test_projection_is_deterministic_and_reimport_is_idempotent(tmp_path: Path) -> None:
    copied = copy_bundle(tmp_path)
    first = tmp_path / "first.db"
    second = tmp_path / "nested" / "second.db"
    build_projection(BUNDLE_DIR, first)
    build_projection(copied, second)
    assert first.read_bytes() == second.read_bytes()
    assert sha256_file(first) == sha256_file(second)
    assert dump_rows(first) == dump_rows(second)

    before_bytes = first.read_bytes()
    before_rows = dump_rows(first)
    build_projection(BUNDLE_DIR, first)
    assert first.read_bytes() == before_bytes
    assert dump_rows(first) == before_rows
    assert not list(tmp_path.rglob("*.tmp"))


def test_multi_round_reviews_stay_separate_rows(tmp_path: Path) -> None:
    output = tmp_path / "projection.db"
    build_projection(BUNDLE_DIR, output)
    connection = connect(output)
    try:
        multi = connection.execute(
            """
            SELECT task_id, COUNT(*) AS rounds FROM review_round
            GROUP BY task_id HAVING rounds > 1
            """
        ).fetchall()
        assert len(multi) == 1
        task_id = multi[0]["task_id"]
        rows = connection.execute(
            "SELECT review_round, source_path, source_sha256 FROM review_round "
            "WHERE task_id = ? ORDER BY review_round",
            (task_id,),
        ).fetchall()
        assert [row["review_round"] for row in rows] == [1, 2]
        assert rows[0]["source_path"] != rows[1]["source_path"]
        assert rows[0]["source_sha256"] != rows[1]["source_sha256"]

        pairs = connection.execute(
            """
            SELECT r.source_path AS review_path, c.source_path AS candidate_path
            FROM review_round AS r
            JOIN candidate_manifest AS c
              ON c.task_id = r.task_id AND c.candidate_round = r.review_round
            """
        ).fetchall()
        assert len(pairs) == 5
        assert all(pair["review_path"] != pair["candidate_path"] for pair in pairs)
    finally:
        connection.close()


def test_checkpoint_record_types_stay_distinct(tmp_path: Path) -> None:
    output = tmp_path / "projection.db"
    build_projection(BUNDLE_DIR, output)
    connection = connect(output)
    try:
        by_type = {
            row["record_type"]: row["n"]
            for row in connection.execute(
                "SELECT record_type, COUNT(*) AS n FROM checkpoint_record GROUP BY record_type"
            )
        }
        assert by_type == {"sprint-close-record": 1, "task-checkpoint": 3}
        close_rows = connection.execute(
            "SELECT task_id FROM checkpoint_record WHERE record_type = 'sprint-close-record'"
        ).fetchall()
        assert len(close_rows) == 1
        assert close_rows[0]["task_id"] is None
        task_rows = connection.execute(
            "SELECT task_id FROM checkpoint_record WHERE record_type = 'task-checkpoint'"
        ).fetchall()
        assert all(row["task_id"] is not None for row in task_rows)

        dr_scopes = connection.execute(
            "SELECT scope, coverage_disposition FROM coverage_entry WHERE scope LIKE '%DR1%'"
        ).fetchall()
        assert len(dr_scopes) == 1
        assert dr_scopes[0]["coverage_disposition"] == "out-of-scope"
        assert (
            connection.execute(
                "SELECT COUNT(*) FROM checkpoint_record WHERE source_path = ?",
                (dr_scopes[0]["scope"],),
            ).fetchone()[0]
            == 0
        )
        assert (
            connection.execute(
                "SELECT COUNT(*) FROM document_record WHERE source_path = ?",
                (dr_scopes[0]["scope"],),
            ).fetchone()[0]
            == 0
        )
    finally:
        connection.close()


def test_every_row_carries_bundle_provenance(tmp_path: Path) -> None:
    output = tmp_path / "projection.db"
    build_projection(BUNDLE_DIR, output)
    connection = connect(output)
    try:
        for name in PROVENANCE_TABLES:
            orphans = connection.execute(
                f"""
                SELECT COUNT(*) FROM "{name}" AS projected
                LEFT JOIN document_record AS document
                  ON document.source_path = projected.source_path
                 AND document.source_sha256 = projected.source_sha256
                WHERE document.source_path IS NULL
                """
            ).fetchone()[0]
            assert orphans == 0, name
        digests = {
            row["source_path"]: row["source_sha256"]
            for row in connection.execute("SELECT source_path, source_sha256 FROM document_record")
        }
        assert len(digests) == 19
        for source_path, digest in digests.items():
            actual = sha256_file(BUNDLE_DIR / "documents" / source_path)
            assert actual == digest
    finally:
        connection.close()


def test_projection_has_no_interpretation_columns(tmp_path: Path) -> None:
    output = tmp_path / "projection.db"
    build_projection(BUNDLE_DIR, output)
    connection = connect(output)
    try:
        for name in table_names(connection):
            columns = {
                row["name"] for row in connection.execute(f'PRAGMA table_info("{name}")').fetchall()
            }
            assert columns.isdisjoint(FORBIDDEN_COLUMNS), name
    finally:
        connection.close()


def test_invalid_bundle_is_rejected_without_touching_output(tmp_path: Path) -> None:
    copied = copy_bundle(tmp_path)
    target = copied / "documents" / "docs" / "PLAN.md"
    data = bytearray(target.read_bytes())
    data[0] ^= 0xFF
    target.write_bytes(bytes(data))

    output = tmp_path / "projection.db"
    with pytest.raises(ProjectionError):
        build_projection(copied, output)
    assert not output.exists()

    assert main(["build-projection", "--bundle", str(copied), "--output", str(output)]) == 1
    assert not output.exists()


def test_cli_builds_projection(tmp_path: Path) -> None:
    output = tmp_path / "projection.db"
    result = main(["build-projection", "--bundle", str(BUNDLE_DIR), "--output", str(output)])
    assert result == 0
    assert output.is_file()
    connection = connect(output)
    try:
        assert connection.execute("SELECT COUNT(*) FROM task").fetchone()[0] == 6
    finally:
        connection.close()
    assert main(["--version"]) == 0
