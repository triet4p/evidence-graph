"""Deterministic SQLite projection rebuilt from a closed evidence bundle.

The projection is a pure function of the bundle bytes: the bundle
manifest, the captured documents, and the sprint plan document inside
the bundle. No checkout, network, or clock input is read, and every
row carries bundle-relative source provenance (path plus SHA-256), so
rebuilding the same bundle always yields the same rows.

Rows are keyed by their exact source identity, never by task alone or
by file name alone: each review round, candidate manifest, and
checkpoint record is a separate row linked to the document it was
derived from. This module records identity and provenance only; it
contains no interpretation of document contents beyond the structural
identifiers parsed below.

Every bound table also carries deployment partition columns: tenant
is the sprint the row belongs to, scope is the bundle snapshot, and
version is the immutable revision (always 1). They are physical
placement for typed binding only; they add no evidence content, and
keys and foreign keys are tenant-scoped composites over the logical
identities above.
"""

from __future__ import annotations

import hashlib
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from evidence_graph.bundle import (
    DOCUMENTS_DIRNAME,
    MANIFEST_FILENAME,
    BundleManifest,
    DocumentRecord,
    load_manifest,
    sha256_file,
    validate_bundle,
)

__all__ = [
    "CHECKPOINT_ROLES",
    "ProjectionError",
    "ProjectionReport",
    "build_projection",
]

_APPLICATION_ID = 0x45565031  # fixed marker, "EVP1"; part of every rebuild
_USER_VERSION = 2

REVIEW_ROLE = "task-review"
CANDIDATE_ROLE = "task-manifest"
CHECKPOINT_ROLES = frozenset({"task-checkpoint", "sprint-close-record"})
SPRINT_PLAN_ROLE = "claims-plan"
SPRINT_PLANS_DIRNAME = "sprint-plans"

_TASK_LINE = re.compile(
    r"^\s*-\s*\[[^\]]*\]\s*\*\*(?P<task>[^*·]+?)\s*·.*?—\s*(?P<route>[^*]+?)\.\*\*"
)
_REVIEW_STEM = re.compile(r"^(?P<owner>.+)-R(?P<round>\d+)$")
_CHECKPOINT_STEM = re.compile(r"^(?P<owner>.+)-C(?P<round>\d+)$")

_SCHEMA = """\
CREATE TABLE bundle_snapshot (
    snapshot_id TEXT PRIMARY KEY,
    format_version TEXT NOT NULL,
    source_repository TEXT NOT NULL,
    milestone_commit TEXT NOT NULL,
    range_base_exclusive TEXT NOT NULL,
    manifest_source_path TEXT NOT NULL,
    manifest_sha256 TEXT NOT NULL
) STRICT;
CREATE TABLE document_record (
    source_path TEXT NOT NULL,
    role TEXT NOT NULL,
    provenance TEXT NOT NULL,
    designation TEXT NOT NULL,
    revision_commit TEXT,
    blob TEXT,
    source_sha256 TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    snapshot_id TEXT NOT NULL REFERENCES bundle_snapshot (snapshot_id),
    tenant TEXT NOT NULL,
    scope TEXT NOT NULL,
    version INTEGER NOT NULL,
    PRIMARY KEY (tenant, source_path)
) STRICT;
CREATE TABLE sprint (
    sprint_id TEXT NOT NULL,
    source_path TEXT NOT NULL UNIQUE,
    source_sha256 TEXT NOT NULL,
    source_size_bytes INTEGER NOT NULL,
    snapshot_id TEXT NOT NULL REFERENCES bundle_snapshot (snapshot_id),
    tenant TEXT NOT NULL,
    scope TEXT NOT NULL,
    version INTEGER NOT NULL,
    PRIMARY KEY (tenant, sprint_id),
    FOREIGN KEY (tenant, source_path) REFERENCES document_record (tenant, source_path)
) STRICT;
CREATE TABLE task (
    task_id TEXT NOT NULL,
    sprint_id TEXT NOT NULL,
    route TEXT NOT NULL,
    source_path TEXT NOT NULL,
    source_sha256 TEXT NOT NULL,
    source_size_bytes INTEGER NOT NULL,
    tenant TEXT NOT NULL,
    scope TEXT NOT NULL,
    version INTEGER NOT NULL,
    PRIMARY KEY (tenant, task_id),
    FOREIGN KEY (tenant, sprint_id) REFERENCES sprint (tenant, sprint_id),
    FOREIGN KEY (tenant, source_path) REFERENCES document_record (tenant, source_path)
) STRICT;
CREATE TABLE review_round (
    task_id TEXT NOT NULL,
    review_round INTEGER NOT NULL,
    source_path TEXT NOT NULL,
    source_sha256 TEXT NOT NULL,
    source_size_bytes INTEGER NOT NULL,
    tenant TEXT NOT NULL,
    scope TEXT NOT NULL,
    version INTEGER NOT NULL,
    PRIMARY KEY (tenant, source_path),
    UNIQUE (tenant, task_id, review_round),
    FOREIGN KEY (tenant, task_id) REFERENCES task (tenant, task_id),
    FOREIGN KEY (tenant, source_path) REFERENCES document_record (tenant, source_path)
) STRICT;
CREATE TABLE candidate_manifest (
    task_id TEXT NOT NULL,
    candidate_round INTEGER NOT NULL,
    source_path TEXT NOT NULL,
    source_sha256 TEXT NOT NULL,
    source_size_bytes INTEGER NOT NULL,
    tenant TEXT NOT NULL,
    scope TEXT NOT NULL,
    version INTEGER NOT NULL,
    PRIMARY KEY (tenant, source_path),
    UNIQUE (tenant, task_id, candidate_round),
    FOREIGN KEY (tenant, task_id) REFERENCES task (tenant, task_id),
    FOREIGN KEY (tenant, source_path) REFERENCES document_record (tenant, source_path)
) STRICT;
CREATE TABLE checkpoint_record (
    record_type TEXT NOT NULL,
    owner_id TEXT NOT NULL,
    checkpoint_round INTEGER NOT NULL,
    task_id TEXT,
    source_path TEXT NOT NULL,
    source_sha256 TEXT NOT NULL,
    source_size_bytes INTEGER NOT NULL,
    tenant TEXT NOT NULL,
    scope TEXT NOT NULL,
    version INTEGER NOT NULL,
    PRIMARY KEY (tenant, source_path),
    FOREIGN KEY (tenant, task_id) REFERENCES task (tenant, task_id),
    FOREIGN KEY (tenant, source_path) REFERENCES document_record (tenant, source_path)
) STRICT;
CREATE TABLE coverage_entry (
    scope TEXT PRIMARY KEY,
    coverage_disposition TEXT NOT NULL,
    note TEXT NOT NULL,
    snapshot_id TEXT NOT NULL REFERENCES bundle_snapshot (snapshot_id)
) STRICT;
CREATE TABLE chain_entry (
    snapshot_id TEXT NOT NULL REFERENCES bundle_snapshot (snapshot_id),
    ordinal INTEGER NOT NULL,
    "commit" TEXT NOT NULL,
    kind TEXT NOT NULL,
    PRIMARY KEY (snapshot_id, ordinal)
) STRICT;
CREATE TABLE bundle_limitation (
    snapshot_id TEXT NOT NULL REFERENCES bundle_snapshot (snapshot_id),
    ordinal INTEGER NOT NULL,
    limitation_text TEXT NOT NULL,
    PRIMARY KEY (snapshot_id, ordinal)
) STRICT;
"""


class ProjectionError(ValueError):
    """Raised when a bundle cannot be projected without losing identity."""


@dataclass(frozen=True, slots=True)
class ProjectionReport:
    """Row counts produced by one deterministic rebuild."""

    snapshot_id: str
    row_counts: dict[str, int]


@dataclass(frozen=True, slots=True)
class _TaskRow:
    task_id: str
    route: str


def _stem_identity(doc: DocumentRecord, pattern: re.Pattern[str], kind: str) -> tuple[str, int]:
    name = Path(doc.path).name
    if name.endswith(".manifest.json"):
        base = name[: -len(".manifest.json")]
    else:
        base = Path(name).stem
    match = pattern.match(base)
    if match is None:
        raise ProjectionError(f"{doc.path}: cannot parse {kind} identity from {base!r}")
    return match.group("owner"), int(match.group("round"))


def _parse_tasks(plan_text: str, source_path: str) -> tuple[_TaskRow, ...]:
    tasks: list[_TaskRow] = []
    seen: set[str] = set()
    for line in plan_text.splitlines():
        match = _TASK_LINE.match(line)
        if match is None:
            continue
        task_id = match.group("task").strip()
        route = match.group("route").strip()
        if not task_id or not route:
            raise ProjectionError(f"{source_path}: empty task or route in plan line")
        if task_id in seen:
            raise ProjectionError(f"{source_path}: duplicate task {task_id!r} in plan")
        seen.add(task_id)
        tasks.append(_TaskRow(task_id=task_id, route=route))
    if not tasks:
        raise ProjectionError(f"{source_path}: no task lines found in sprint plan")
    return tuple(sorted(tasks, key=lambda row: row.task_id))


def _find_sprint_plan(manifest: BundleManifest) -> DocumentRecord:
    plans = [
        doc
        for doc in manifest.documents
        if doc.role == SPRINT_PLAN_ROLE and SPRINT_PLANS_DIRNAME in Path(doc.path).parts
    ]
    if len(plans) != 1:
        raise ProjectionError(
            f"expected exactly one {SPRINT_PLANS_DIRNAME} plan document, found {len(plans)}"
        )
    return plans[0]


def _require_known_task(task_ids: set[str], owner: str, doc: DocumentRecord) -> None:
    if owner not in task_ids:
        raise ProjectionError(f"{doc.path}: owner {owner!r} is not a task in the sprint plan")


def build_projection(bundle_dir: Path, output_path: Path) -> ProjectionReport:
    """Rebuild the SQLite projection at ``output_path`` from ``bundle_dir`` alone.

    The bundle is validated first; an invalid bundle raises
    ProjectionError and leaves any existing output untouched. The new
    database is written to a sibling temporary file and moved into
    place only after a successful commit, and rows are inserted in
    sorted order inside one transaction with fixed pragmas, so
    rebuilding identical bundle bytes yields an identical file.
    """
    report = validate_bundle(bundle_dir)
    if not report.ok:
        raise ProjectionError(
            "bundle does not validate; affected scope: " + ", ".join(report.affected_scope)
        )
    manifest = load_manifest(bundle_dir)

    plan_doc = _find_sprint_plan(manifest)
    plan_path = bundle_dir / DOCUMENTS_DIRNAME / plan_doc.path
    try:
        plan_text = plan_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ProjectionError(f"{plan_doc.path}: unreadable sprint plan: {exc}") from exc
    tasks = _parse_tasks(plan_text, plan_doc.path)
    task_ids = {row.task_id for row in tasks}
    sprint_id = Path(plan_doc.path).stem

    documents = tuple(sorted(manifest.documents, key=lambda doc: doc.path))
    reviews: list[tuple[str, int, DocumentRecord]] = []
    candidates: list[tuple[str, int, DocumentRecord]] = []
    checkpoints: list[tuple[str, str, int, str | None, DocumentRecord]] = []
    for doc in documents:
        if doc.role == REVIEW_ROLE:
            owner, round_no = _stem_identity(doc, _REVIEW_STEM, "review")
            _require_known_task(task_ids, owner, doc)
            reviews.append((owner, round_no, doc))
        elif doc.role == CANDIDATE_ROLE:
            owner, round_no = _stem_identity(doc, _REVIEW_STEM, "candidate manifest")
            _require_known_task(task_ids, owner, doc)
            candidates.append((owner, round_no, doc))
        elif doc.role in CHECKPOINT_ROLES:
            owner, round_no = _stem_identity(doc, _CHECKPOINT_STEM, "checkpoint record")
            linked = owner if owner in task_ids else None
            checkpoints.append((doc.role, owner, round_no, linked, doc))
    reviews.sort(key=lambda row: (row[0], row[1], row[2].path))
    candidates.sort(key=lambda row: (row[0], row[1], row[2].path))
    checkpoints.sort(key=lambda row: row[4].path)

    manifest_path = bundle_dir / MANIFEST_FILENAME
    manifest_digest = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    if manifest_digest != sha256_file(manifest_path):
        raise ProjectionError("manifest digest changed while reading the bundle")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_name(output_path.name + ".tmp")
    tmp_path.unlink(missing_ok=True)
    row_counts: dict[str, int] = {}
    try:
        connection = sqlite3.connect(tmp_path)
        try:
            connection.execute("PRAGMA journal_mode = DELETE")
            connection.execute("PRAGMA synchronous = FULL")
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute(f"PRAGMA application_id = {_APPLICATION_ID}")
            connection.execute(f"PRAGMA user_version = {_USER_VERSION}")
            connection.executescript(_SCHEMA)
            with connection:
                connection.execute(
                    "INSERT INTO bundle_snapshot VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        manifest.snapshot_id,
                        manifest.format_version,
                        manifest.source.repository,
                        manifest.source.milestone_commit,
                        manifest.source.range_base_exclusive,
                        MANIFEST_FILENAME,
                        manifest_digest,
                    ),
                )
                row_counts["bundle_snapshot"] = 1
                connection.executemany(
                    "INSERT INTO document_record VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    [
                        (
                            doc.path,
                            doc.role,
                            doc.provenance,
                            doc.designation,
                            doc.revision_commit,
                            doc.blob,
                            doc.sha256,
                            doc.size_bytes,
                            manifest.snapshot_id,
                            sprint_id,
                            manifest.snapshot_id,
                            1,
                        )
                        for doc in documents
                    ],
                )
                row_counts["document_record"] = len(documents)
                connection.execute(
                    "INSERT INTO sprint VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        sprint_id,
                        plan_doc.path,
                        plan_doc.sha256,
                        plan_doc.size_bytes,
                        manifest.snapshot_id,
                        sprint_id,
                        manifest.snapshot_id,
                        1,
                    ),
                )
                row_counts["sprint"] = 1
                connection.executemany(
                    "INSERT INTO task VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    [
                        (
                            row.task_id,
                            sprint_id,
                            row.route,
                            plan_doc.path,
                            plan_doc.sha256,
                            plan_doc.size_bytes,
                            sprint_id,
                            manifest.snapshot_id,
                            1,
                        )
                        for row in tasks
                    ],
                )
                row_counts["task"] = len(tasks)
                connection.executemany(
                    "INSERT INTO review_round VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    [
                        (
                            owner,
                            round_no,
                            doc.path,
                            doc.sha256,
                            doc.size_bytes,
                            sprint_id,
                            manifest.snapshot_id,
                            1,
                        )
                        for owner, round_no, doc in reviews
                    ],
                )
                row_counts["review_round"] = len(reviews)
                connection.executemany(
                    "INSERT INTO candidate_manifest VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    [
                        (
                            owner,
                            round_no,
                            doc.path,
                            doc.sha256,
                            doc.size_bytes,
                            sprint_id,
                            manifest.snapshot_id,
                            1,
                        )
                        for owner, round_no, doc in candidates
                    ],
                )
                row_counts["candidate_manifest"] = len(candidates)
                connection.executemany(
                    "INSERT INTO checkpoint_record VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    [
                        (
                            kind,
                            owner,
                            round_no,
                            linked,
                            doc.path,
                            doc.sha256,
                            doc.size_bytes,
                            sprint_id,
                            manifest.snapshot_id,
                            1,
                        )
                        for kind, owner, round_no, linked, doc in checkpoints
                    ],
                )
                row_counts["checkpoint_record"] = len(checkpoints)
                connection.executemany(
                    "INSERT INTO coverage_entry VALUES (?, ?, ?, ?)",
                    [
                        (entry.scope, entry.status, entry.note, manifest.snapshot_id)
                        for entry in sorted(manifest.coverage, key=lambda item: item.scope)
                    ],
                )
                row_counts["coverage_entry"] = len(manifest.coverage)
                connection.executemany(
                    "INSERT INTO chain_entry VALUES (?, ?, ?, ?)",
                    [
                        (manifest.snapshot_id, ordinal, entry.commit, entry.kind)
                        for ordinal, entry in enumerate(manifest.source.chain)
                    ],
                )
                row_counts["chain_entry"] = len(manifest.source.chain)
                connection.executemany(
                    "INSERT INTO bundle_limitation VALUES (?, ?, ?)",
                    [
                        (manifest.snapshot_id, ordinal, text)
                        for ordinal, text in enumerate(manifest.limitations)
                    ],
                )
                row_counts["bundle_limitation"] = len(manifest.limitations)
        finally:
            connection.close()
        tmp_path.replace(output_path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise
    return ProjectionReport(snapshot_id=manifest.snapshot_id, row_counts=row_counts)
