"""Typed reads and Link traversal over the real projection file.

Every expectation is derived from the projection rows themselves via
independent read-only queries; nothing about the captured sprint is
stated in this file. Absent edges are asserted absent by comparing
against the same oracle, never synthesized.
"""

from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path

import pytest

from evidence_graph.binding import BindingRefused, Wiring, bind
from evidence_graph.bundle import sha256_file
from evidence_graph.model import (
    CANDIDATE_MANIFEST,
    CHECKPOINT_RECORD,
    DOCUMENT_RECORD,
    REVIEW_ROUND,
    SPRINT,
    TASK,
    CandidateManifest,
    CheckpointRecord,
    DocumentRecord,
    ReviewRound,
    Sprint,
    Task,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
PROJECTION_DB = REPO_ROOT / "data" / "projection.db"


@pytest.fixture(scope="module")
def wiring() -> Wiring:
    return bind(PROJECTION_DB)


def oracle(query: str, parameters: tuple[object, ...] = ()) -> list[tuple[object, ...]]:
    connection = sqlite3.connect(f"file:{PROJECTION_DB.as_posix()}?mode=ro", uri=True)
    try:
        return connection.execute(query, parameters).fetchall()
    finally:
        connection.close()


def keys(rows: object) -> list[str]:
    return [row.key for row in rows]  # type: ignore[attr-defined]


def test_typed_reads_return_exactly_the_projection_rows(wiring: Wiring) -> None:
    expectations = (
        (SPRINT, Sprint, "SELECT sprint_id FROM sprint ORDER BY sprint_id"),
        (TASK, Task, "SELECT task_id FROM task ORDER BY task_id"),
        (
            REVIEW_ROUND,
            ReviewRound,
            "SELECT source_path FROM review_round ORDER BY source_path",
        ),
        (
            CANDIDATE_MANIFEST,
            CandidateManifest,
            "SELECT source_path FROM candidate_manifest ORDER BY source_path",
        ),
        (
            CHECKPOINT_RECORD,
            CheckpointRecord,
            "SELECT source_path FROM checkpoint_record ORDER BY source_path",
        ),
        (
            DOCUMENT_RECORD,
            DocumentRecord,
            "SELECT source_path FROM document_record ORDER BY source_path",
        ),
    )
    for definition, target, query_text in expectations:
        page = wiring.read_all(definition, target)
        assert keys(page.rows) == [row[0] for row in oracle(query_text)], definition.identity


def test_typed_values_match_projection_columns(wiring: Wiring) -> None:
    tasks = {row.key: row for row in wiring.read_all(TASK, Task).rows}
    for task_id, route, sha, size in oracle(
        "SELECT task_id, route, source_sha256, source_size_bytes FROM task"
    ):
        row = tasks[task_id]  # type: ignore[index]
        assert row.values["route"] == route
        assert row.values["source_sha256"] == sha
        assert row.values["source_size_bytes"] == size
        assert type(row.values["source_size_bytes"]) is int

    reviews = {row.key: row for row in wiring.read_all(REVIEW_ROUND, ReviewRound).rows}
    for path, round_no in oracle("SELECT source_path, review_round FROM review_round"):
        assert reviews[path].values["review_round"] == round_no  # type: ignore[index]
        assert type(reviews[path].values["review_round"]) is int  # type: ignore[index]

    documents = {row.key: row for row in wiring.read_all(DOCUMENT_RECORD, DocumentRecord).rows}
    for path, revision, blob in oracle(
        "SELECT source_path, revision_commit, blob FROM document_record"
    ):
        assert documents[path].values["revision_commit"] == revision  # type: ignore[index]
        assert documents[path].values["blob"] == blob  # type: ignore[index]


def test_sprint_task_and_source_edges(wiring: Wiring) -> None:
    sprint = wiring.read_all(SPRINT, Sprint).rows[0]
    sprint_tasks = wiring.traverse_many(SPRINT, sprint, "tasks", TASK, Task)
    assert keys(sprint_tasks) == [
        row[0] for row in oracle("SELECT task_id FROM task ORDER BY task_id")
    ]

    sprint_source = wiring.traverse_one(SPRINT, sprint, "source", DOCUMENT_RECORD, DocumentRecord)
    assert sprint_source is not None
    assert sprint_source.key == oracle("SELECT source_path FROM sprint")[0][0]

    for task_row in sprint_tasks:
        reached_sprint = wiring.traverse_one(TASK, task_row, "sprint", SPRINT, Sprint)
        assert reached_sprint is not None
        assert reached_sprint.key == sprint.key
        reached_source = wiring.traverse_one(
            TASK, task_row, "source", DOCUMENT_RECORD, DocumentRecord
        )
        assert reached_source is not None
        assert reached_source.key == task_row.values["source_path"]


def test_task_review_candidate_checkpoint_edges_match_projection(wiring: Wiring) -> None:
    per_task_queries = (
        (
            "reviews",
            REVIEW_ROUND,
            ReviewRound,
            "SELECT source_path FROM review_round WHERE task_id = ? ORDER BY source_path",
        ),
        (
            "candidates",
            CANDIDATE_MANIFEST,
            CandidateManifest,
            "SELECT source_path FROM candidate_manifest WHERE task_id = ? ORDER BY source_path",
        ),
        (
            "checkpoints",
            CHECKPOINT_RECORD,
            CheckpointRecord,
            "SELECT source_path FROM checkpoint_record WHERE task_id = ? ORDER BY source_path",
        ),
    )
    for task_row in wiring.read_all(TASK, Task).rows:
        for link_name, definition, target, query_text in per_task_queries:
            reached = wiring.traverse_many(TASK, task_row, link_name, definition, target)
            expected = [row[0] for row in oracle(query_text, (task_row.key,))]
            assert keys(reached) == expected, (task_row.key, link_name)


def test_reverse_edges_and_source_reach_document_rows(wiring: Wiring) -> None:
    document_keys = {row[0] for row in oracle("SELECT source_path FROM document_record")}
    reverse_checks = (
        (REVIEW_ROUND, ReviewRound, "SELECT task_id, source_path FROM review_round"),
        (
            CANDIDATE_MANIFEST,
            CandidateManifest,
            "SELECT task_id, source_path FROM candidate_manifest",
        ),
        (CHECKPOINT_RECORD, CheckpointRecord, "SELECT task_id, source_path FROM checkpoint_record"),
    )
    for definition, target, query_text in reverse_checks:
        rows = {row.key: row for row in wiring.read_all(definition, target).rows}
        for task_id, source_path in oracle(query_text):
            row = rows[source_path]  # type: ignore[index]
            reached_source = wiring.traverse_one(
                definition, row, "source", DOCUMENT_RECORD, DocumentRecord
            )
            assert reached_source is not None
            assert reached_source.key == source_path
            assert reached_source.key in document_keys
            reached_task = wiring.traverse_one(definition, row, "task", TASK, Task)
            if task_id is None:
                assert reached_task is None
            else:
                assert reached_task is not None
                assert reached_task.key == task_id


def test_absent_edges_stay_absent(wiring: Wiring) -> None:
    # Tasks the projection gives no candidate/checkpoint rows for must
    # traverse to nothing, and the sprint-level checkpoint record must
    # reach no task: absence in the file is absence in the graph.
    tasks_without_candidates = [
        row[0]
        for row in oracle(
            "SELECT task_id FROM task WHERE task_id NOT IN "
            "(SELECT task_id FROM candidate_manifest) ORDER BY task_id"
        )
    ]
    task_rows = {row.key: row for row in wiring.read_all(TASK, Task).rows}
    for task_id in tasks_without_candidates:
        reached = wiring.traverse_many(
            TASK,
            task_rows[task_id],
            "candidates",
            CANDIDATE_MANIFEST,
            CandidateManifest,  # type: ignore[index]
        )
        assert reached == ()

    taskless = [
        row[0] for row in oracle("SELECT source_path FROM checkpoint_record WHERE task_id IS NULL")
    ]
    checkpoint_rows = {
        row.key: row for row in wiring.read_all(CHECKPOINT_RECORD, CheckpointRecord).rows
    }
    for path in taskless:
        reached = wiring.traverse_one(
            CHECKPOINT_RECORD,
            checkpoint_rows[path],
            "task",
            TASK,
            Task,  # type: ignore[index]
        )
        assert reached is None


def test_read_all_pages_to_exhaustion(tmp_path: Path) -> None:
    # More rows than one query page (and more than the page size used
    # internally) must still come back whole: read_all follows the
    # cursor instead of silently truncating at the first page.
    copied = tmp_path / "projection-paging.db"
    shutil.copyfile(PROJECTION_DB, copied)
    connection = sqlite3.connect(copied)
    try:
        tenant, scope = connection.execute("SELECT tenant, scope FROM sprint").fetchone()
        connection.executemany(
            "INSERT INTO document_record VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    f"documents/paging-fixture-{index:03d}.md",
                    "verification-metadata",
                    "tracked-in-repo",
                    "revision",
                    "0" * 40,
                    "0" * 40,
                    f"{index:064x}",
                    1,
                    scope,
                    tenant,
                    scope,
                    1,
                )
                for index in range(90)
            ],
        )
        connection.commit()
        expected = connection.execute("SELECT COUNT(*) FROM document_record").fetchone()[0]
    finally:
        connection.close()

    page = bind(copied).read_all(DOCUMENT_RECORD, DocumentRecord)
    assert page.next_cursor is None
    assert page.count == expected
    assert len(page.rows) == expected
    assert keys(page.rows) == sorted(keys(page.rows))


def test_bind_refuses_incompatible_schema_without_touching_file(tmp_path: Path) -> None:
    incompatible = tmp_path / "incompatible.db"
    connection = sqlite3.connect(incompatible)
    try:
        connection.execute("CREATE TABLE sprint (unrelated TEXT)")
        connection.commit()
    finally:
        connection.close()
    before = sha256_file(incompatible)

    with pytest.raises(BindingRefused) as raised:
        bind(incompatible)

    assert raised.value.diagnostics
    assert sha256_file(incompatible) == before


def test_sprint_to_document_chain(wiring: Wiring) -> None:
    sprint = wiring.read_all(SPRINT, Sprint).rows[0]
    document_keys = {row[0] for row in oracle("SELECT source_path FROM document_record")}
    for task_row in wiring.traverse_many(SPRINT, sprint, "tasks", TASK, Task):
        for link_name, definition, target in (
            ("reviews", REVIEW_ROUND, ReviewRound),
            ("candidates", CANDIDATE_MANIFEST, CandidateManifest),
            ("checkpoints", CHECKPOINT_RECORD, CheckpointRecord),
        ):
            for child in wiring.traverse_many(TASK, task_row, link_name, definition, target):
                source = wiring.traverse_one(
                    definition, child, "source", DOCUMENT_RECORD, DocumentRecord
                )
                assert source is not None
                assert source.key in document_keys
