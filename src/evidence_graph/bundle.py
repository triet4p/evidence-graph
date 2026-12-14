"""Closed offline evidence bundle: manifest loading, validation, summary.

A bundle is a directory holding ``manifest.json`` plus the captured
documents under ``documents/``. Everything here is computed from the
bundle bytes alone: no repository checkout, network, or clock is read,
so the same bytes always yield the same snapshot ID and summary.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

BUNDLE_FORMAT_VERSION = "evidence-bundle/1"
MANIFEST_FILENAME = "manifest.json"
DOCUMENTS_DIRNAME = "documents"

_SNAPSHOT_DOMAIN = b"evidence-bundle-snapshot/1\n"
_CHUNK_SIZE = 1024 * 1024

Provenance = Literal["tracked-in-repo", "separately-provided-ignored"]
Designation = Literal["revision", "snapshot"]
CoverageStatus = Literal["present", "partial", "confirmed-missing", "out-of-scope"]
ItemStatus = Literal["valid", "digest-mismatch", "size-mismatch", "missing", "extra"]

__all__ = [
    "BUNDLE_FORMAT_VERSION",
    "DOCUMENTS_DIRNAME",
    "MANIFEST_FILENAME",
    "BundleError",
    "BundleManifest",
    "ChainEntry",
    "CoverageEntry",
    "CoverageStatus",
    "Designation",
    "DocumentRecord",
    "ItemValidation",
    "Provenance",
    "SourceIdentity",
    "ValidationReport",
    "compute_snapshot_id",
    "coverage_for",
    "load_manifest",
    "sha256_bytes",
    "sha256_file",
    "summarize_bundle",
    "validate_bundle",
]


class BundleError(ValueError):
    """Raised when a bundle directory has no usable manifest."""


@dataclass(frozen=True, slots=True)
class DocumentRecord:
    """One captured document: identity, provenance, and content digest."""

    path: str
    role: str
    provenance: Provenance
    designation: Designation
    revision_commit: str | None
    blob: str | None
    sha256: str
    size_bytes: int


@dataclass(frozen=True, slots=True)
class CoverageEntry:
    """Coverage status for one exact path or scope pattern."""

    scope: str
    status: CoverageStatus
    note: str


@dataclass(frozen=True, slots=True)
class ChainEntry:
    """One commit of the fixed source range, by kind."""

    commit: str
    kind: str


@dataclass(frozen=True, slots=True)
class SourceIdentity:
    """Logical identity of the source the documents were captured from."""

    repository: str
    milestone_commit: str
    range_base_exclusive: str
    chain: tuple[ChainEntry, ...]


@dataclass(frozen=True, slots=True)
class BundleManifest:
    """The bundle manifest: source identity, inventory, and coverage."""

    format_version: str
    source: SourceIdentity
    documents: tuple[DocumentRecord, ...]
    coverage: tuple[CoverageEntry, ...]
    limitations: tuple[str, ...]
    snapshot_id: str


@dataclass(frozen=True, slots=True)
class ItemValidation:
    """Per-document validation outcome; mismatches are never silently accepted."""

    path: str
    role: str | None
    status: ItemStatus
    expected_sha256: str | None
    actual_sha256: str | None


@dataclass(frozen=True, slots=True)
class ValidationReport:
    """Bundle validation result, including the scope each failure affects."""

    format_version: str
    manifest_snapshot_id: str
    recomputed_snapshot_id: str
    snapshot_matches: bool
    items: tuple[ItemValidation, ...]
    affected_scope: tuple[str, ...]
    ok: bool


def sha256_bytes(data: bytes) -> str:
    """Return the SHA-256 hex digest of ``data``."""
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    """Return the SHA-256 hex digest of a file, read in chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(_CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def compute_snapshot_id(documents: Sequence[DocumentRecord]) -> str:
    """Recompute the snapshot ID from a document inventory.

    The ID covers only the format version and each document's path,
    size, and digest, canonically encoded and sorted by path. It has
    no checkout, network, or time input, so identical bundle bytes
    always recompute to the identical ID.
    """
    entries = [
        {"path": doc.path, "sha256": doc.sha256, "size_bytes": doc.size_bytes}
        for doc in sorted(documents, key=lambda doc: doc.path)
    ]
    canonical = json.dumps(
        {"documents": entries, "format": BUNDLE_FORMAT_VERSION},
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(_SNAPSHOT_DOMAIN + canonical).hexdigest()


def _require_str(record: dict[str, object], key: str, where: str) -> str:
    value = record.get(key)
    if not isinstance(value, str) or not value:
        raise BundleError(f"{where}: expected a non-empty string for {key!r}")
    return value


def _optional_str(record: dict[str, object], key: str, where: str) -> str | None:
    value = record.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise BundleError(f"{where}: expected a string or null for {key!r}")
    return value


def _parse_document(raw: object, index: int) -> DocumentRecord:
    where = f"documents[{index}]"
    if not isinstance(raw, dict):
        raise BundleError(f"{where}: expected an object")
    provenance = _require_str(raw, "provenance", where)
    designation = _require_str(raw, "designation", where)
    if provenance not in ("tracked-in-repo", "separately-provided-ignored"):
        raise BundleError(f"{where}: unknown provenance {provenance!r}")
    if designation not in ("revision", "snapshot"):
        raise BundleError(f"{where}: unknown designation {designation!r}")
    size = raw.get("size_bytes")
    if not isinstance(size, int) or isinstance(size, bool) or size < 0:
        raise BundleError(f"{where}: expected a non-negative integer for 'size_bytes'")
    return DocumentRecord(
        path=_require_str(raw, "path", where),
        role=_require_str(raw, "role", where),
        provenance=provenance,  # type: ignore[arg-type]
        designation=designation,  # type: ignore[arg-type]
        revision_commit=_optional_str(raw, "revision_commit", where),
        blob=_optional_str(raw, "blob", where),
        sha256=_require_str(raw, "sha256", where),
        size_bytes=size,
    )


def _parse_chain_entry(raw: object, index: int) -> ChainEntry:
    where = f"chain[{index}]"
    if not isinstance(raw, dict):
        raise BundleError(f"{where}: expected an object")
    return ChainEntry(
        commit=_require_str(raw, "commit", where), kind=_require_str(raw, "kind", where)
    )


def _parse_coverage(raw: object, index: int) -> CoverageEntry:
    where = f"coverage[{index}]"
    if not isinstance(raw, dict):
        raise BundleError(f"{where}: expected an object")
    status = _require_str(raw, "status", where)
    if status not in ("present", "partial", "confirmed-missing", "out-of-scope"):
        raise BundleError(f"{where}: unknown status {status!r}")
    return CoverageEntry(
        scope=_require_str(raw, "scope", where),
        status=status,  # type: ignore[arg-type]
        note=_require_str(raw, "note", where),
    )


def load_manifest(bundle_dir: Path) -> BundleManifest:
    """Load and structurally check ``manifest.json`` inside ``bundle_dir``.

    Raises BundleError when the manifest is absent or malformed. Content
    digest mismatches are not raised here; see validate_bundle.
    """
    manifest_path = bundle_dir / MANIFEST_FILENAME
    if not manifest_path.is_file():
        raise BundleError(f"no {MANIFEST_FILENAME} in bundle directory")
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BundleError(f"unreadable manifest: {exc}") from exc
    if not isinstance(data, dict):
        raise BundleError("manifest: expected a JSON object")
    format_version = _require_str(data, "format", "manifest")
    if format_version != BUNDLE_FORMAT_VERSION:
        raise BundleError(f"manifest: unsupported format {format_version!r}")
    source_raw = data.get("source")
    if not isinstance(source_raw, dict):
        raise BundleError("manifest.source: expected an object")
    range_raw = source_raw.get("range")
    if not isinstance(range_raw, dict):
        raise BundleError("manifest.source.range: expected an object")
    chain_raw = source_raw.get("chain")
    if not isinstance(chain_raw, list):
        raise BundleError("manifest.source.chain: expected a list")
    chain = tuple(_parse_chain_entry(entry, i) for i, entry in enumerate(chain_raw))
    documents_raw = data.get("documents")
    coverage_raw = data.get("coverage")
    if not isinstance(documents_raw, list):
        raise BundleError("manifest.documents: expected a list")
    if not isinstance(coverage_raw, list):
        raise BundleError("manifest.coverage: expected a list")
    limitations_raw = data.get("limitations", [])
    if not isinstance(limitations_raw, list) or not all(
        isinstance(item, str) for item in limitations_raw
    ):
        raise BundleError("manifest.limitations: expected a list of strings")
    return BundleManifest(
        format_version=format_version,
        source=SourceIdentity(
            repository=_require_str(source_raw, "repository", "manifest.source"),
            milestone_commit=_require_str(source_raw, "milestone_commit", "manifest.source"),
            range_base_exclusive=_require_str(range_raw, "base_exclusive", "range"),
            chain=chain,
        ),
        documents=tuple(_parse_document(raw, i) for i, raw in enumerate(documents_raw)),
        coverage=tuple(_parse_coverage(raw, i) for i, raw in enumerate(coverage_raw)),
        limitations=tuple(limitations_raw),
        snapshot_id=_require_str(data, "snapshot_id", "manifest"),
    )


def coverage_for(manifest: BundleManifest, scope: str) -> CoverageEntry | None:
    """Return the exact-scope coverage entry, or None when unlisted."""
    for entry in manifest.coverage:
        if entry.scope == scope:
            return entry
    return None


def validate_bundle(bundle_dir: Path) -> ValidationReport:
    """Validate every bundle document against the manifest digests.

    A digest or size mismatch invalidates only that item and records
    its path and role in ``affected_scope``; it is never silently
    accepted. Missing documents and files not in the manifest are
    likewise reported. The snapshot ID is recomputed from the actual
    document bytes present in the bundle.
    """
    manifest = load_manifest(bundle_dir)
    documents_dir = bundle_dir / DOCUMENTS_DIRNAME
    items: list[ItemValidation] = []
    affected: list[str] = []
    actual_records: list[DocumentRecord] = []
    known_paths: set[str] = set()
    for doc in manifest.documents:
        known_paths.add(doc.path)
        file_path = documents_dir / doc.path
        if not file_path.is_file():
            items.append(ItemValidation(doc.path, doc.role, "missing", doc.sha256, None))
            affected.append(f"{doc.path} (role: {doc.role})")
            continue
        actual_sha = sha256_file(file_path)
        actual_records.append(
            DocumentRecord(
                path=doc.path,
                role=doc.role,
                provenance=doc.provenance,
                designation=doc.designation,
                revision_commit=doc.revision_commit,
                blob=doc.blob,
                sha256=actual_sha,
                size_bytes=file_path.stat().st_size,
            )
        )
        if actual_sha != doc.sha256:
            status: ItemStatus = "digest-mismatch"
        elif file_path.stat().st_size != doc.size_bytes:
            status = "size-mismatch"
        else:
            status = "valid"
        items.append(ItemValidation(doc.path, doc.role, status, doc.sha256, actual_sha))
        if status != "valid":
            affected.append(f"{doc.path} (role: {doc.role})")
    if documents_dir.is_dir():
        for file_path in sorted(documents_dir.rglob("*")):
            if file_path.is_file():
                relative = file_path.relative_to(documents_dir).as_posix()
                if relative not in known_paths:
                    items.append(
                        ItemValidation(relative, None, "extra", None, sha256_file(file_path))
                    )
                    affected.append(f"{relative} (role: not in manifest)")
    recomputed = compute_snapshot_id(actual_records)
    snapshot_matches = recomputed == manifest.snapshot_id
    ok = snapshot_matches and all(item.status == "valid" for item in items)
    return ValidationReport(
        format_version=manifest.format_version,
        manifest_snapshot_id=manifest.snapshot_id,
        recomputed_snapshot_id=recomputed,
        snapshot_matches=snapshot_matches,
        items=tuple(items),
        affected_scope=tuple(affected),
        ok=ok,
    )


def summarize_bundle(bundle_dir: Path) -> dict[str, object]:
    """Regenerate the bundle report from the bundle bytes alone.

    The result depends only on the manifest and document bytes in
    ``bundle_dir`` — no checkout, network, or clock — so regenerating
    it from a copy of the bundle at another location yields an
    identical report.
    """
    manifest = load_manifest(bundle_dir)
    report = validate_bundle(bundle_dir)
    by_role: dict[str, int] = {}
    by_provenance: dict[str, int] = {}
    by_designation: dict[str, int] = {}
    for doc in manifest.documents:
        by_role[doc.role] = by_role.get(doc.role, 0) + 1
        by_provenance[doc.provenance] = by_provenance.get(doc.provenance, 0) + 1
        by_designation[doc.designation] = by_designation.get(doc.designation, 0) + 1
    coverage_counts: dict[str, int] = {}
    for entry in manifest.coverage:
        coverage_counts[entry.status] = coverage_counts.get(entry.status, 0) + 1
    return {
        "format": manifest.format_version,
        "snapshot_id": manifest.snapshot_id,
        "recomputed_snapshot_id": report.recomputed_snapshot_id,
        "snapshot_matches": report.snapshot_matches,
        "valid": report.ok,
        "affected_scope": list(report.affected_scope),
        "source": {
            "repository": manifest.source.repository,
            "milestone_commit": manifest.source.milestone_commit,
            "range_base_exclusive": manifest.source.range_base_exclusive,
            "chain": [{"commit": c.commit, "kind": c.kind} for c in manifest.source.chain],
        },
        "counts": {
            "documents": len(manifest.documents),
            "by_role": dict(sorted(by_role.items())),
            "by_provenance": dict(sorted(by_provenance.items())),
            "by_designation": dict(sorted(by_designation.items())),
            "coverage": dict(sorted(coverage_counts.items())),
        },
        "documents": [
            {
                "path": doc.path,
                "role": doc.role,
                "provenance": doc.provenance,
                "designation": doc.designation,
                "revision_commit": doc.revision_commit,
                "blob": doc.blob,
                "sha256": doc.sha256,
                "size_bytes": doc.size_bytes,
            }
            for doc in sorted(manifest.documents, key=lambda doc: doc.path)
        ],
        "coverage": [
            {"scope": entry.scope, "status": entry.status, "note": entry.note}
            for entry in manifest.coverage
        ],
        "limitations": list(manifest.limitations),
    }
