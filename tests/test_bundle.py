"""Bundle validation tests, exercised against copies of the real bundle."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from evidence_graph.bundle import (
    coverage_for,
    load_manifest,
    summarize_bundle,
    validate_bundle,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
BUNDLE_DIR = REPO_ROOT / "evidence_bundle"


def copy_bundle(tmp_path: Path) -> Path:
    copied = tmp_path / "bundle-copy"
    shutil.copytree(BUNDLE_DIR, copied)
    return copied


def item_statuses(bundle_dir: Path) -> dict[str, str]:
    return {item.path: item.status for item in validate_bundle(bundle_dir).items}


def test_checked_in_bundle_validates() -> None:
    manifest = load_manifest(BUNDLE_DIR)
    report = validate_bundle(BUNDLE_DIR)
    assert report.ok
    assert report.snapshot_matches
    assert report.recomputed_snapshot_id == manifest.snapshot_id == report.manifest_snapshot_id
    assert len(report.items) == len(manifest.documents) == 19
    assert all(item.status == "valid" for item in report.items)
    assert report.affected_scope == ()


def test_snapshot_id_and_summary_are_location_independent(tmp_path: Path) -> None:
    copied = copy_bundle(tmp_path)
    original = summarize_bundle(BUNDLE_DIR)
    regenerated = summarize_bundle(copied)
    assert regenerated["snapshot_id"] == original["snapshot_id"]
    assert regenerated == original
    assert regenerated["counts"] == {
        "documents": 19,
        "by_role": {
            "claims-plan": 2,
            "sprint-close-record": 1,
            "task-checkpoint": 3,
            "task-manifest": 5,
            "task-review": 7,
            "verification-metadata": 1,
        },
        "by_provenance": {"separately-provided-ignored": 5, "tracked-in-repo": 14},
        "by_designation": {"revision": 14, "snapshot": 5},
        "coverage": {"out-of-scope": 6, "present": 19},
    }


def test_digest_mismatch_invalidates_item_and_reports_scope(tmp_path: Path) -> None:
    copied = copy_bundle(tmp_path)
    rel = "docs/PLAN.md"
    target = copied / "documents" / rel
    data = bytearray(target.read_bytes())
    data[0] ^= 0xFF
    target.write_bytes(bytes(data))
    report = validate_bundle(copied)
    assert not report.ok
    assert not report.snapshot_matches
    statuses = item_statuses(copied)
    assert statuses[rel] == "digest-mismatch"
    assert sum(1 for status in statuses.values() if status == "valid") == 18
    assert any(rel in scope for scope in report.affected_scope)
    summary = summarize_bundle(copied)
    assert summary["valid"] is False
    assert any(rel in scope for scope in summary["affected_scope"])  # type: ignore[arg-type]


def test_missing_document_is_not_silently_accepted(tmp_path: Path) -> None:
    copied = copy_bundle(tmp_path)
    rel = "artifacts/sprint-58/reviews/S58-T03-R1.md"
    (copied / "documents" / rel).unlink()
    report = validate_bundle(copied)
    assert not report.ok
    assert {item.path: item.status for item in report.items}[rel] == "missing"
    assert any(rel in scope for scope in report.affected_scope)


def test_extra_document_is_reported(tmp_path: Path) -> None:
    copied = copy_bundle(tmp_path)
    stray = copied / "documents" / "docs" / "stray.txt"
    stray.write_text("not in manifest", encoding="utf-8")
    report = validate_bundle(copied)
    assert not report.ok
    assert {item.path: item.status for item in report.items}["docs/stray.txt"] == "extra"


def test_manifest_absent_route_is_out_of_scope_not_missing() -> None:
    manifest = load_manifest(BUNDLE_DIR)
    for scope in (
        "artifacts/sprint-58/reviews/S58-T05-R1.manifest.json",
        "artifacts/sprint-58/reviews/S58-T05-R2.manifest.json",
    ):
        entry = coverage_for(manifest, scope)
        assert entry is not None
        assert entry.status == "out-of-scope"
    assert coverage_for(manifest, "artifacts/sprint-58/reviews/S58-T03-R1.md") is not None
    assert coverage_for(manifest, "not/listed/anywhere.md") is None


def test_missing_manifest_raises(tmp_path: Path) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(ValueError, match="manifest"):
        validate_bundle(empty)
