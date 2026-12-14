"""Typed ontology over the evidence projection.

A sprint contains tasks; a task carries review rounds, candidate
manifests and checkpoint records; every such row was derived from one
source document in the closed bundle. The declarations below pin those
identities and relationships as versioned Codology definitions. They
are pure metadata: how each definition maps onto the physical
projection tables is a separate binding concern, and no row value is
stated anywhere in this module.
"""

from __future__ import annotations

from codology import (
    DefinitionKey,
    LinkedDeclarations,
    LoadedDeclarations,
    ModuleDeclarations,
    Snapshot,
    link,
    load,
    snapshot,
)
from codology.declarations import Field, Link, Module, ObjectType

SPRINT = DefinitionKey("evidence_graph.sprint", "1.0.0")
TASK = DefinitionKey("evidence_graph.task", "1.0.0")
REVIEW_ROUND = DefinitionKey("evidence_graph.review_round", "1.0.0")
CANDIDATE_MANIFEST = DefinitionKey("evidence_graph.candidate_manifest", "1.0.0")
CHECKPOINT_RECORD = DefinitionKey("evidence_graph.checkpoint_record", "1.0.0")
DOCUMENT_RECORD = DefinitionKey("evidence_graph.document_record", "1.0.0")

# Snapshot documents carry no revision identity; revision rows do. The
# column is always selected, but its value may be absent.
NULLABLE_TEXT = Field(str, required=True, nullable=True)


class DocumentRecord(ObjectType):
    """One captured bundle document, keyed by its bundle-relative path."""

    identity = DOCUMENT_RECORD.identity
    version = DOCUMENT_RECORD.version
    source_path: str
    role: str
    provenance: str
    designation: str
    revision_commit = NULLABLE_TEXT
    blob = NULLABLE_TEXT
    source_sha256: str
    size_bytes: int
    snapshot_id: str


class Sprint(ObjectType):
    """The sprint whose plan and gate records the projection captures."""

    identity = SPRINT.identity
    version = SPRINT.version
    sprint_id: str
    source_path: str
    source_sha256: str
    source_size_bytes: int
    snapshot_id: str
    tasks = Link["Task", "many", "navigable", "optional"]
    source = Link[DocumentRecord, "one", "navigable", "required"]


class Task(ObjectType):
    """One planned task, with the route the plan assigns to it."""

    identity = TASK.identity
    version = TASK.version
    task_id: str
    route: str
    source_path: str
    source_sha256: str
    source_size_bytes: int
    sprint = Link[Sprint, "one", "navigable", "required"]
    reviews = Link["ReviewRound", "many", "navigable", "optional"]
    candidates = Link["CandidateManifest", "many", "navigable", "optional"]
    checkpoints = Link["CheckpointRecord", "many", "navigable", "optional"]
    source = Link[DocumentRecord, "one", "navigable", "required"]


class ReviewRound(ObjectType):
    """One review of a task candidate, keyed by its source document."""

    identity = REVIEW_ROUND.identity
    version = REVIEW_ROUND.version
    review_round: int
    source_path: str
    source_sha256: str
    source_size_bytes: int
    task = Link[Task, "one", "navigable", "required"]
    source = Link[DocumentRecord, "one", "navigable", "required"]


class CandidateManifest(ObjectType):
    """One frozen candidate for a task review, keyed by its document."""

    identity = CANDIDATE_MANIFEST.identity
    version = CANDIDATE_MANIFEST.version
    candidate_round: int
    source_path: str
    source_sha256: str
    source_size_bytes: int
    task = Link[Task, "one", "navigable", "required"]
    source = Link[DocumentRecord, "one", "navigable", "required"]


class CheckpointRecord(ObjectType):
    """One checkpoint record; sprint-level records name no task."""

    identity = CHECKPOINT_RECORD.identity
    version = CHECKPOINT_RECORD.version
    record_type: str
    owner_id: str
    checkpoint_round: int
    source_path: str
    source_sha256: str
    source_size_bytes: int
    task = Link[Task, "one", "navigable", "optional"]
    source = Link[DocumentRecord, "one", "navigable", "required"]


class EvidenceGraph(Module):
    """Ownership boundary for the projection ontology definitions."""

    identity = "evidence_graph"
    version = "1.0.0"
    exports = (
        Sprint,
        Task,
        ReviewRound,
        CandidateManifest,
        CheckpointRecord,
        DocumentRecord,
    )


DEFINITIONS: tuple[type[ObjectType], ...] = (
    Sprint,
    Task,
    ReviewRound,
    CandidateManifest,
    CheckpointRecord,
    DocumentRecord,
)
EVIDENCE_GRAPH_GROUP = ModuleDeclarations(EvidenceGraph, DEFINITIONS)


def load_model() -> LoadedDeclarations:
    """Load the ontology definitions; no reference is resolved yet."""
    return load(EVIDENCE_GRAPH_GROUP)


def link_model() -> LinkedDeclarations:
    """Resolve every Link in the ontology against the loaded definitions."""
    return link(load_model())


def build_snapshot() -> Snapshot:
    """Publish the linked ontology graph as an immutable snapshot."""
    return snapshot(link_model())


__all__ = [
    "CANDIDATE_MANIFEST",
    "CHECKPOINT_RECORD",
    "DEFINITIONS",
    "DOCUMENT_RECORD",
    "EVIDENCE_GRAPH_GROUP",
    "REVIEW_ROUND",
    "SPRINT",
    "TASK",
    "CandidateManifest",
    "CheckpointRecord",
    "DocumentRecord",
    "EvidenceGraph",
    "ReviewRound",
    "Sprint",
    "Task",
    "build_snapshot",
    "link_model",
    "load_model",
]
