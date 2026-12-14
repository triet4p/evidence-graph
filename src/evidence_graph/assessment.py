"""Typed assessment results and the governed Function call wiring.

``assess_task`` runs the read-only assessment Function over one bound
projection through the pinned ``call_function`` gate and decodes its
canonical JSON result into the typed ``Assessment`` dataclass, validating
the verdict vocabulary on both sides of the call. ``assess_sprint`` repeats
that per task and aggregates without hiding non-SUPPORTED detail.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from codology import (
    DefinitionKey,
    LogicalType,
    ModuleDeclarations,
    Principal,
    QueryPolicy,
    link,
    load,
    snapshot,
)
from codology.adapters.value_codec import FieldCodec
from codology.read.function_read import FunctionReads

from evidence_graph.binding import BINDINGS, Wiring, bind
from evidence_graph.model import EVIDENCE_GRAPH_GROUP, SPRINT, TASK, Sprint, Task

__all__ = [
    "Assessment",
    "AssessmentError",
    "GateStatus",
    "Ground",
    "SprintAssessment",
    "Verdict",
    "assess_sprint",
    "assess_task",
]


Verdict = Literal["SUPPORTED", "GAP", "CONFLICT", "UNKNOWN"]
GateStatus = Literal["SUPPORTED", "GAP", "CONFLICT", "UNKNOWN", "NOT_APPLICABLE", "HISTORY"]

_SYSTEM_COLUMNS = frozenset({"tenant", "scope", "version"})


class AssessmentError(ValueError):
    """A Function result did not carry a well-formed assessment payload."""


@dataclass(frozen=True, slots=True)
class Ground:
    """One cited fact behind a gate status: where it was read and what it says."""

    gate: str
    status: GateStatus
    detail: str
    source_path: str = ""
    sha256: str = ""
    line: int | None = None
    commit: str = ""


@dataclass(frozen=True, slots=True)
class Assessment:
    """The typed result of assessing one task's gate evidence."""

    task_id: str
    route: str
    snapshot_id: str
    verdict: Verdict
    authorized_round: int | None
    gates: Mapping[str, GateStatus]
    grounds: tuple[Ground, ...]


@dataclass(frozen=True, slots=True)
class SprintAssessment:
    """Per-task assessments plus the aggregate verdict and per-verdict counts."""

    snapshot_id: str
    verdict: Verdict
    counts: Mapping[Verdict, int]
    assessments: tuple[Assessment, ...]


def worst(statuses: list[GateStatus]) -> Verdict:
    if "CONFLICT" in statuses:
        return "CONFLICT"
    if "GAP" in statuses:
        return "GAP"
    if "UNKNOWN" in statuses:
        return "UNKNOWN"
    return "SUPPORTED"


def _text_codec(name: str) -> FieldCodec:
    return FieldCodec(name, LogicalType.TEXT, lambda value: type(value) is str, True, False)


class _FunctionAuthority:
    """Live Function read authority backed by one bound projection wiring."""

    def __init__(self, wiring: Wiring) -> None:
        self._wiring = wiring
        self._policies: dict[DefinitionKey, QueryPolicy] = {}
        for binding in BINDINGS:
            definition = DefinitionKey(binding.identity, binding.version)
            columns = frozenset(binding.columns) | _SYSTEM_COLUMNS
            self._policies[definition] = QueryPolicy(
                definition=definition,
                principal=wiring.principal.identity,
                tenant=wiring.principal.tenant,
                operations=frozenset({"projection", "predicate", "order", "cursor", "count"}),
                fields={
                    "projection": columns,
                    "predicate": frozenset({"task_id", "sprint_id", binding.key_column}),
                    "order": frozenset({binding.key_column}),
                    "cursor": columns,
                },
                revision="evidence-assessment-read-1",
            )

    def read_grant(self, definition: DefinitionKey):  # type: ignore[no-untyped-def]
        return self._wiring.grants.get(definition)

    def query_policy(self, definition: DefinitionKey):  # type: ignore[no-untyped-def]
        return self._policies.get(definition)

    def permits_definition(self, definition: DefinitionKey) -> bool:
        return definition in self._wiring.grants

    def permits_link(self, source: DefinitionKey, name: str, target: DefinitionKey) -> bool:
        return any(
            edge.name == name
            for edge in self._wiring.graph.outgoing(source)
            if edge.target == target
        )


class _Assessor:
    """One bound projection plus the pinned Function call wiring over it."""

    def __init__(self, database: Path) -> None:
        from codology.host.read.function_call import (
            bind_function,
            bind_function_contract,
        )

        from evidence_graph.assess import (
            ASSESS_TASK,
            INVOKE_PERMISSION,
            AssessTask,
            _AssessmentModule,
        )

        self._wiring = bind(database)
        linked = link(
            load(EVIDENCE_GRAPH_GROUP, ModuleDeclarations(_AssessmentModule, (AssessTask,)))
        )
        self._linked = linked
        published = snapshot(linked)
        bound = bind_function(published, ASSESS_TASK)
        self._bound = bound
        self._contract = bind_function_contract(
            linked,
            bound,
            {"task_id": _text_codec("task_id"), "bundle_root": _text_codec("bundle_root")},
            _text_codec("result"),
        )
        self._principal = Principal(
            self._wiring.principal.identity,
            self._wiring.principal.tenant,
            self._wiring.principal.permissions | {INVOKE_PERMISSION},
        )
        self._reads = FunctionReads(
            provider=self._wiring.provider, authority=_FunctionAuthority(self._wiring)
        )

    def task_ids(self) -> tuple[str, ...]:
        page = self._wiring.read_all(TASK, Task)
        return tuple(sorted(str(row.values["task_id"]) for row in page.rows))

    def snapshot_id(self) -> str:
        page = self._wiring.read_all(SPRINT, Sprint)
        if len(page.rows) != 1:
            raise AssessmentError("projection does not hold exactly one sprint row")
        return str(page.rows[0].values["snapshot_id"])

    def assess(self, bundle_root: Path, task_id: str) -> Assessment:
        from codology.host.read.function_call import call_function

        result = call_function(
            published=snapshot(self._linked),
            bound=self._bound,
            linked=self._linked,
            principal=self._principal,
            contract=self._contract,
            parameters={"task_id": task_id, "bundle_root": str(bundle_root)},
            reads=self._reads,
        )
        return _decode_assessment(result.value, task_id)


def _decode_assessment(raw: object, task_id: str) -> Assessment:
    if not isinstance(raw, str):
        raise AssessmentError("function result is not assessment text")
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise AssessmentError("function result is not assessment JSON") from exc
    if not isinstance(payload, Mapping):
        raise AssessmentError("assessment payload is not an object")
    verdict = payload.get("verdict")
    if verdict not in ("SUPPORTED", "GAP", "CONFLICT", "UNKNOWN"):
        raise AssessmentError(f"assessment verdict {verdict!r} is outside the vocabulary")
    if payload.get("task_id") != task_id:
        raise AssessmentError("assessment payload names another task")
    authorized = payload.get("authorized_round")
    if authorized is not None and type(authorized) is not int:
        raise AssessmentError("authorized_round is not an integer or null")
    raw_gates = payload.get("gates")
    if not isinstance(raw_gates, Mapping):
        raise AssessmentError("assessment gates are missing")
    gates: dict[str, GateStatus] = {}
    for gate, status in raw_gates.items():
        if status not in ("SUPPORTED", "GAP", "CONFLICT", "UNKNOWN", "NOT_APPLICABLE", "HISTORY"):
            raise AssessmentError(f"gate {gate!r} status {status!r} is outside the vocabulary")
        gates[str(gate)] = status  # type: ignore[assignment]
    raw_grounds = payload.get("grounds")
    if not isinstance(raw_grounds, list):
        raise AssessmentError("assessment grounds are missing")
    grounds: list[Ground] = []
    for item in raw_grounds:
        if not isinstance(item, Mapping):
            raise AssessmentError("assessment ground is not an object")
        status = item.get("status")
        if status not in ("SUPPORTED", "GAP", "CONFLICT", "UNKNOWN", "NOT_APPLICABLE", "HISTORY"):
            raise AssessmentError(f"ground status {status!r} is outside the vocabulary")
        line = item.get("line")
        if line is not None and type(line) is not int:
            raise AssessmentError("ground line is not an integer or null")
        grounds.append(
            Ground(
                gate=str(item.get("gate", "")),
                status=status,  # type: ignore[arg-type]
                detail=str(item.get("detail", "")),
                source_path=str(item.get("source_path", "")),
                sha256=str(item.get("sha256", "")),
                line=line,
                commit=str(item.get("commit", "")),
            )
        )
    return Assessment(
        task_id=task_id,
        route=str(payload.get("route", "")),
        snapshot_id=str(payload.get("snapshot_id", "")),
        verdict=verdict,  # type: ignore[assignment]
        authorized_round=authorized,
        gates=gates,
        grounds=tuple(grounds),
    )


def assess_task(database: Path, bundle_root: Path, task_id: str) -> Assessment:
    """Assess one task in ``database`` against the documents in ``bundle_root``."""
    return _Assessor(database).assess(bundle_root, task_id)


def assess_sprint(database: Path, bundle_root: Path) -> SprintAssessment:
    """Assess every task of the sprint bound in ``database``.

    The aggregate verdict is SUPPORTED only when every task assessment is
    SUPPORTED; otherwise it takes the worst per-task verdict by the same
    CONFLICT, GAP, UNKNOWN precedence, and ``counts`` keeps the non-SUPPORTED
    detail instead of hiding it behind the aggregate label.
    """
    assessor = _Assessor(database)
    assessments = tuple(assessor.assess(bundle_root, task_id) for task_id in assessor.task_ids())
    counts: dict[Verdict, int] = {"SUPPORTED": 0, "GAP": 0, "CONFLICT": 0, "UNKNOWN": 0}
    for assessment in assessments:
        counts[assessment.verdict] += 1
    verdict = worst([a.verdict for a in assessments]) if assessments else "UNKNOWN"
    return SprintAssessment(
        snapshot_id=assessor.snapshot_id(),
        verdict=verdict,
        counts=counts,
        assessments=assessments,
    )
