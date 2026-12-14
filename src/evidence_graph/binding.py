"""Bind the ontology declarations to the SQLite projection file.

The mapping names the physical tables, key columns and foreign keys
the declared Links travel along, plus the deployment partition
columns (tenant, scope, revision) every bound table carries. Binding
only checks and reads: it never creates, seeds, resets or migrates the
source file. ``check_binding`` seals the validated graph to one exact
file through the SQLite preflight, and ``bind`` refuses any file whose
schema does not match, leaving it exactly as found.

The single sprint captured in the projection is the tenant partition
and its bundle snapshot is the scope; both are read from the file at
bind time, never stated here. Traversal goes through the bound link
graph one governed hop at a time: an optional absent edge returns no
row, and a required absent edge is refused by the engine rather than
filled in.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import cast

from codology import (
    Comparison,
    DefinitionKey,
    LinkBinding,
    OrderBy,
    Principal,
    Provider,
    QueryPage,
    QueryRow,
    ReadGrant,
    query,
)
from codology.adapters.sqlite.link_execution import (
    LinkMappingProof,
    execute_link_edge,
)
from codology.adapters.sqlite.preflight import (
    HostPreflight,
    PreflightReport,
    preflight_binding,
)
from codology.adapters.sqlite.provider import SQLiteProvider
from codology.adapters.value_codec import StorageProfile
from codology.model.validation import ValidationDiagnostic, validate_modules
from codology.read.link_graph import BoundLink, BoundLinkGraph
from codology.read.link_plan import LinkRoutePlan, plan_link_route
from codology.read.mapping import ResourceBinding

from evidence_graph.model import (
    CANDIDATE_MANIFEST,
    CHECKPOINT_RECORD,
    DOCUMENT_RECORD,
    EVIDENCE_GRAPH_GROUP,
    REVIEW_ROUND,
    SPRINT,
    TASK,
)

SESSION = "sqlite:evidence-graph"
PROVIDER_NAME = "evidence-graph"
READER_IDENTITY = "evidence-reader"

_DEFINITIONS = (
    SPRINT,
    TASK,
    REVIEW_ROUND,
    CANDIDATE_MANIFEST,
    CHECKPOINT_RECORD,
    DOCUMENT_RECORD,
)

SPRINT_BINDING = ResourceBinding(
    SPRINT.identity,
    SPRINT.version,
    "sprint",
    ("sprint_id", "source_path", "source_sha256", "source_size_bytes", "snapshot_id"),
    key_column="sprint_id",
    version_column="version",
    tenant_column="tenant",
    scope_column="scope",
    links=(
        LinkBinding("tasks", TASK, "navigable", "sprint_id", foreign_key_side="target"),
        LinkBinding("source", DOCUMENT_RECORD, "navigable", "source_path"),
    ),
)
TASK_BINDING = ResourceBinding(
    TASK.identity,
    TASK.version,
    "task",
    ("task_id", "route", "source_path", "source_sha256", "source_size_bytes", "sprint_id"),
    key_column="task_id",
    version_column="version",
    tenant_column="tenant",
    scope_column="scope",
    links=(
        LinkBinding("sprint", SPRINT, "navigable", "sprint_id"),
        LinkBinding("reviews", REVIEW_ROUND, "navigable", "task_id", foreign_key_side="target"),
        LinkBinding(
            "candidates", CANDIDATE_MANIFEST, "navigable", "task_id", foreign_key_side="target"
        ),
        LinkBinding(
            "checkpoints", CHECKPOINT_RECORD, "navigable", "task_id", foreign_key_side="target"
        ),
        LinkBinding("source", DOCUMENT_RECORD, "navigable", "source_path"),
    ),
)
REVIEW_ROUND_BINDING = ResourceBinding(
    REVIEW_ROUND.identity,
    REVIEW_ROUND.version,
    "review_round",
    ("task_id", "review_round", "source_path", "source_sha256", "source_size_bytes"),
    key_column="source_path",
    version_column="version",
    tenant_column="tenant",
    scope_column="scope",
    links=(
        LinkBinding("task", TASK, "navigable", "task_id"),
        LinkBinding("source", DOCUMENT_RECORD, "navigable", "source_path", unique_target=True),
    ),
)
CANDIDATE_MANIFEST_BINDING = ResourceBinding(
    CANDIDATE_MANIFEST.identity,
    CANDIDATE_MANIFEST.version,
    "candidate_manifest",
    ("task_id", "candidate_round", "source_path", "source_sha256", "source_size_bytes"),
    key_column="source_path",
    version_column="version",
    tenant_column="tenant",
    scope_column="scope",
    links=(
        LinkBinding("task", TASK, "navigable", "task_id"),
        LinkBinding("source", DOCUMENT_RECORD, "navigable", "source_path", unique_target=True),
    ),
)
CHECKPOINT_RECORD_BINDING = ResourceBinding(
    CHECKPOINT_RECORD.identity,
    CHECKPOINT_RECORD.version,
    "checkpoint_record",
    (
        "record_type",
        "owner_id",
        "checkpoint_round",
        "task_id",
        "source_path",
        "source_sha256",
        "source_size_bytes",
    ),
    key_column="source_path",
    version_column="version",
    tenant_column="tenant",
    scope_column="scope",
    links=(
        LinkBinding("task", TASK, "navigable", "task_id"),
        LinkBinding("source", DOCUMENT_RECORD, "navigable", "source_path", unique_target=True),
    ),
)
DOCUMENT_RECORD_BINDING = ResourceBinding(
    DOCUMENT_RECORD.identity,
    DOCUMENT_RECORD.version,
    "document_record",
    (
        "source_path",
        "role",
        "provenance",
        "designation",
        "revision_commit",
        "blob",
        "source_sha256",
        "size_bytes",
        "snapshot_id",
    ),
    key_column="source_path",
    version_column="version",
    tenant_column="tenant",
    scope_column="scope",
)
BINDINGS: tuple[ResourceBinding, ...] = (
    SPRINT_BINDING,
    TASK_BINDING,
    REVIEW_ROUND_BINDING,
    CANDIDATE_MANIFEST_BINDING,
    CHECKPOINT_RECORD_BINDING,
    DOCUMENT_RECORD_BINDING,
)

_PERMITTED_LINKS: frozenset[tuple[DefinitionKey, str, DefinitionKey]] = frozenset(
    (
        DefinitionKey(binding.identity, binding.version),
        link.name,
        link.target,
    )
    for binding in BINDINGS
    for link in binding.links
)
_LINK_NAMES: Mapping[DefinitionKey, frozenset[str]] = MappingProxyType(
    {
        definition: frozenset(
            name for source, name, _target in _PERMITTED_LINKS if source == definition
        )
        for definition in _DEFINITIONS
    }
)


class BindingRefused(ValueError):
    """A database file does not carry the schema this binding claims."""

    diagnostics: tuple[ValidationDiagnostic, ...]

    def __init__(self, diagnostics: Sequence[ValidationDiagnostic]) -> None:
        self.diagnostics = tuple(diagnostics)
        detail = "; ".join(
            f"{diagnostic.code}: {diagnostic.message}" for diagnostic in self.diagnostics
        )
        super().__init__(f"binding refused: {detail}" if detail else "binding refused.")


def read_permission(definition: DefinitionKey) -> str:
    """The exact permission string a projection read grant carries."""
    return f"{definition.identity}.read"


def check_binding(database: Path) -> PreflightReport:
    """Preflight the projection mapping against one exact file."""
    return preflight_binding(
        validate_modules(EVIDENCE_GRAPH_GROUP),
        HostPreflight(
            StorageProfile.SQLITE,
            Path(database),
            BINDINGS,
            Provider(PROVIDER_NAME, "sqlite"),
        ),
    )


class _Authority:
    """Route authority limited to the projection definitions and links."""

    def permits_definition(self, definition: DefinitionKey) -> bool:
        return definition in _DEFINITIONS

    def permits_link(self, source: DefinitionKey, name: str, target: DefinitionKey) -> bool:
        return (source, name, target) in _PERMITTED_LINKS


class _Capabilities:
    """Capability claim limited to one governed link hop from a bound source."""

    def supports_route(self, plan: LinkRoutePlan) -> bool:
        names = _LINK_NAMES.get(plan.source, frozenset())
        return plan.hops == 1 and bool(plan.edges) and plan.edges[0].name in names


def _plan_link_edge(
    graph: BoundLinkGraph,
    source_definition: DefinitionKey,
    link_name: str,
    target: DefinitionKey,
) -> tuple[BoundLink, LinkRoutePlan]:
    """Resolve one declared edge by name and plan its single governed hop."""
    edge = next(
        (item for item in graph.outgoing(source_definition) if item.name == link_name),
        None,
    )
    if edge is None or edge.target != target:
        raise ValueError(f"link {link_name!r} is not mapped for {source_definition.identity!r}.")
    plan = plan_link_route(
        graph,
        source_definition,
        (edge,),
        authority=_Authority(),
        capabilities=_Capabilities(),
        max_hops=1,
    )
    return plan.edges[0], plan


def _bind_partitions(database: Path) -> tuple[str, str]:
    """Read the file's single tenant and scope partitions for wiring.

    The projection captures exactly one sprint from one bundle
    snapshot; those two stored identities pin the reader's grants.
    """
    connection = sqlite3.connect(f"file:{database.as_posix()}?mode=ro", uri=True)
    try:
        rows = connection.execute("SELECT sprint_id, snapshot_id FROM sprint").fetchall()
    finally:
        connection.close()
    if len(rows) != 1:
        raise BindingRefused(())
    sprint_id, snapshot_id = rows[0]
    return str(sprint_id), str(snapshot_id)


@dataclass(frozen=True, slots=True)
class Wiring:
    """Assembled read authority over one preflighted projection file.

    ``bind`` is the only constructor callers should need: it refuses
    files that fail preflight before any provider is created.
    """

    database: Path
    provider: SQLiteProvider
    principal: Principal
    grants: Mapping[DefinitionKey, ReadGrant]
    graph: BoundLinkGraph
    proof: LinkMappingProof

    def read_all[T](self, definition: DefinitionKey, target: type[T]) -> QueryPage[T]:
        """Read every granted row of one definition, ordered by key.

        Pages by cursor to exhaustion: the returned page holds all
        rows and no continuation cursor, so no caller can silently
        observe a truncated set.
        """
        key_column = next(
            binding.key_column
            for binding in BINDINGS
            if DefinitionKey(binding.identity, binding.version) == definition
        )
        rows: list[QueryRow[T]] = []
        cursor: str | None = None
        while True:
            page = query(
                provider=self.provider,
                principal=self.principal,
                grant=self.grants[definition],
                from_=definition,
                target=target,
                order=OrderBy(key_column),
                cursor=cursor,
                limit=100,
            )
            rows.extend(page.rows)
            if page.next_cursor is None:
                return QueryPage(rows=tuple(rows), count=len(rows), next_cursor=None)
            cursor = page.next_cursor

    def traverse_one[S, T](
        self,
        source_definition: DefinitionKey,
        source: QueryRow[S],
        link_name: str,
        target_definition: DefinitionKey,
        target_type: type[T],
    ) -> QueryRow[T] | None:
        """Traverse one bound link to its single target, if present.

        Returns None only for a legitimate optional absence. A missing
        required target is refused by the engine and propagates.
        """
        result = self._execute_edge(
            source_definition, source, link_name, target_definition, target_type
        )
        if not result.present:
            return None
        if len(result.targets) != 1:
            raise LookupError(f"link {link_name!r} has no single readable target.")
        return result.targets[0]

    def traverse_many[S, T](
        self,
        source_definition: DefinitionKey,
        source: QueryRow[S],
        link_name: str,
        target_definition: DefinitionKey,
        target_type: type[T],
    ) -> tuple[QueryRow[T], ...]:
        """Traverse one bound link to every readable target, in key order.

        A source-side reference is executed as one governed edge. A
        target-side ``many`` edge — the foreign key lives on the target
        rows — is read through the same governed query over the bound
        foreign-key column, paged to exhaustion; an absent edge is an
        empty result, never a synthesized row.
        """
        edge, _plan = _plan_link_edge(self.graph, source_definition, link_name, target_definition)
        if edge.foreign_key_side == "source":
            result = self._execute_edge(
                source_definition, source, link_name, target_definition, target_type
            )
            return result.targets
        key_column = next(
            binding.key_column
            for binding in BINDINGS
            if DefinitionKey(binding.identity, binding.version) == target_definition
        )
        rows: list[QueryRow[T]] = []
        cursor: str | None = None
        while True:
            page = query(
                provider=self.provider,
                principal=self.principal,
                grant=self.grants[target_definition],
                from_=target_definition,
                target=target_type,
                order=OrderBy(key_column),
                predicate=Comparison(edge.foreign_key, "==", source.key),
                cursor=cursor,
                limit=100,
            )
            rows.extend(page.rows)
            if page.next_cursor is None:
                return tuple(rows)
            cursor = page.next_cursor

    def _execute_edge[S, T](
        self,
        source_definition: DefinitionKey,
        source: QueryRow[S],
        link_name: str,
        target_definition: DefinitionKey,
        target_type: type[T],
    ):
        _edge, plan = _plan_link_edge(self.graph, source_definition, link_name, target_definition)
        return execute_link_edge(
            provider=self.provider,
            plan=plan,
            proof=self.proof,
            source=cast(QueryRow[object], source),
            principal=self.principal,
            source_grant=self.grants[source_definition],
            target_grant=self.grants[target_definition],
            target_type=target_type,
            authority=_Authority(),
            capabilities=_Capabilities(),
        )


def bind(database: Path) -> Wiring:
    """Preflight ``database`` and assemble the projection read wiring.

    Raises:
        BindingRefused: If preflight reports any diagnostic; the file
            is left exactly as found — never seeded, reset or migrated.
    """
    report = check_binding(database)
    if not report.ok or report.graph is None or report.proof is None:
        raise BindingRefused(report.diagnostics)
    tenant, scope = _bind_partitions(Path(database))
    principal = Principal(
        READER_IDENTITY,
        tenant,
        frozenset(read_permission(definition) for definition in _DEFINITIONS),
    )
    grants = MappingProxyType(
        {
            definition: ReadGrant(
                READER_IDENTITY,
                definition,
                tenant,
                (scope,),
                read_permission(definition),
            )
            for definition in _DEFINITIONS
        }
    )
    return Wiring(
        database=Path(database),
        provider=SQLiteProvider(database, SESSION, BINDINGS),
        principal=principal,
        grants=grants,
        graph=report.graph,
        proof=report.proof,
    )


__all__ = [
    "BINDINGS",
    "CANDIDATE_MANIFEST_BINDING",
    "CHECKPOINT_RECORD_BINDING",
    "DOCUMENT_RECORD_BINDING",
    "PROVIDER_NAME",
    "READER_IDENTITY",
    "REVIEW_ROUND_BINDING",
    "SESSION",
    "SPRINT_BINDING",
    "TASK_BINDING",
    "BindingRefused",
    "Wiring",
    "bind",
    "check_binding",
    "read_permission",
]
