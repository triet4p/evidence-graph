"""Ontology declaration tests: load/link/graph over the pinned wheel."""

from __future__ import annotations

from codology import validate_modules
from codology.read.link_graph import bind_link_graph

from evidence_graph.binding import BINDINGS
from evidence_graph.model import (
    CANDIDATE_MANIFEST,
    CHECKPOINT_RECORD,
    DEFINITIONS,
    DOCUMENT_RECORD,
    EVIDENCE_GRAPH_GROUP,
    REVIEW_ROUND,
    SPRINT,
    TASK,
    build_snapshot,
    link_model,
    load_model,
)

EXPECTED_DEFINITIONS = {
    SPRINT,
    TASK,
    REVIEW_ROUND,
    CANDIDATE_MANIFEST,
    CHECKPOINT_RECORD,
    DOCUMENT_RECORD,
}

EXPECTED_EDGES = {
    (SPRINT, "tasks", TASK, "many", "sprint_id", "target"),
    (SPRINT, "source", DOCUMENT_RECORD, "one", "source_path", "source"),
    (TASK, "sprint", SPRINT, "one", "sprint_id", "source"),
    (TASK, "reviews", REVIEW_ROUND, "many", "task_id", "target"),
    (TASK, "candidates", CANDIDATE_MANIFEST, "many", "task_id", "target"),
    (TASK, "checkpoints", CHECKPOINT_RECORD, "many", "task_id", "target"),
    (TASK, "source", DOCUMENT_RECORD, "one", "source_path", "source"),
    (REVIEW_ROUND, "task", TASK, "one", "task_id", "source"),
    (REVIEW_ROUND, "source", DOCUMENT_RECORD, "one", "source_path", "source"),
    (CANDIDATE_MANIFEST, "task", TASK, "one", "task_id", "source"),
    (CANDIDATE_MANIFEST, "source", DOCUMENT_RECORD, "one", "source_path", "source"),
    (CHECKPOINT_RECORD, "task", TASK, "one", "task_id", "source"),
    (CHECKPOINT_RECORD, "source", DOCUMENT_RECORD, "one", "source_path", "source"),
}


def test_load_link_snapshot_publishes_all_definitions() -> None:
    assert {definition.identity for definition in DEFINITIONS} == {
        key.identity for key in EXPECTED_DEFINITIONS
    }
    loaded = load_model()
    linked = link_model()
    snapshot = build_snapshot()
    assert set(snapshot.entries) == EXPECTED_DEFINITIONS
    assert len(loaded.definitions) == len(DEFINITIONS)
    assert len(linked.definitions) == len(DEFINITIONS)


def test_author_validation_passes() -> None:
    validation = validate_modules(EVIDENCE_GRAPH_GROUP)
    assert validation.ok, validation.diagnostics


def test_bound_graph_carries_exactly_the_declared_edges() -> None:
    graph = bind_link_graph(link_model(), BINDINGS)
    edges = {
        (
            edge.source,
            edge.name,
            edge.target,
            edge.cardinality,
            edge.foreign_key,
            edge.foreign_key_side,
        )
        for edge in graph.edges
    }
    assert edges == EXPECTED_EDGES
    assert {resource.definition for resource in graph.resources.values()} == (EXPECTED_DEFINITIONS)
