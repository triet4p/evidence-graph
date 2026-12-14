"""Hash-verified bundle document reading, parsing and coverage lookup.

A projection row identifies a bundle document by bundle-relative path and
SHA-256. Document bytes are used only when their digest matches the row
that names them; anything else is reported as an unverified content status
by the caller instead of being parsed. Coverage dispositions come from the
bundle manifest, bound to the assessment by snapshot identity.
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from evidence_graph.bundle import DOCUMENTS_DIRNAME, MANIFEST_FILENAME

__all__ = [
    "Coverage",
    "VerifiedText",
    "load_coverage",
    "parse_checkpoint",
    "parse_review",
    "read_verified",
]


_REVIEW_VERDICT_PATTERNS = (
    re.compile(r"\*\*Verdict:\*\*\s*\*\*(PASS|FAIL|changes_requested)\*\*"),
    re.compile(r"^##\s+Verdict\s*\*\*(PASS|FAIL|changes_requested)\*\*", re.MULTILINE),
)
_REVIEW_MANIFEST_CITE = re.compile(r"(?m)^- Manifest:\s*`([^`]+)`")
_MANIFEST_SHA_CITE = re.compile(r"snapshot_sha256=([0-9a-f]{64})")
_CHECKPOINT_MANIFEST = re.compile(r"\*\*Manifest:\*\*\s*`([^`]+)`")
_CHECKPOINT_REVIEW = re.compile(r"\*\*Review reference:\*\*\s*`([^`]+)`")
_CHECKPOINT_COMMIT = re.compile(r"commit `([0-9a-f]{40})` landed .*?base `([0-9a-f]{40})`")


def _line_at(text: str, offset: int) -> int:
    return text[:offset].count("\n") + 1


@dataclass(frozen=True, slots=True)
class VerifiedText:
    """Bundle document bytes bound to the projection row that names them."""

    text: str | None
    content_status: str  # ok | missing-file | hash-mismatch | path-escape | unreadable


def read_verified(bundle_root: Path, source_path: str, expected_sha256: str) -> VerifiedText:
    documents_root = (bundle_root / DOCUMENTS_DIRNAME).resolve()
    target = (documents_root / source_path).resolve()
    if not target.is_relative_to(documents_root):
        return VerifiedText(None, "path-escape")
    try:
        data = target.read_bytes()
    except OSError:
        return VerifiedText(None, "missing-file")
    if hashlib.sha256(data).hexdigest() != expected_sha256:
        return VerifiedText(None, "hash-mismatch")
    try:
        return VerifiedText(data.decode("utf-8"), "ok")
    except UnicodeDecodeError:
        return VerifiedText(None, "unreadable")


def parse_review(text: str) -> tuple[str | None, int | None, str | None]:
    """Return (verdict token, verdict line, cited manifest path) from a review."""
    cited = _REVIEW_MANIFEST_CITE.search(text)
    cited_path = cited.group(1) if cited else None
    for pattern in _REVIEW_VERDICT_PATTERNS:
        match = pattern.search(text)
        if match:
            return match.group(1), _line_at(text, match.start(1)), cited_path
    return None, None, cited_path


def parse_checkpoint(
    text: str,
) -> tuple[str | None, int | None, str | None, str | None, str | None]:
    """Return (manifest sha, sha line, manifest path, review path, commit)."""
    sha_match = _MANIFEST_SHA_CITE.search(text)
    manifest_match = _CHECKPOINT_MANIFEST.search(text)
    review_match = _CHECKPOINT_REVIEW.search(text)
    commit_match = _CHECKPOINT_COMMIT.search(text)
    return (
        sha_match.group(1) if sha_match else None,
        _line_at(text, sha_match.start()) if sha_match else None,
        manifest_match.group(1) if manifest_match else None,
        review_match.group(1) if review_match else None,
        commit_match.group(1) if commit_match else None,
    )


@dataclass(frozen=True, slots=True)
class Coverage:
    """Bundle coverage entries bound to one snapshot by the scratch manifest."""

    available: bool
    entries: tuple[tuple[str, str], ...]  # (scope, disposition), manifest order
    manifest_text: str

    def exact(self, scope: str) -> str | None:
        for entry_scope, status in self.entries:
            if entry_scope == scope:
                return status
        return None

    def for_path(self, path: str) -> str | None:
        """Exact entry, else a pattern entry naming this path, else None."""
        exact = self.exact(path)
        if exact is not None:
            return exact
        for entry_scope, status in self.entries:
            if (
                any(ch in entry_scope for ch in "*?[")
                and entry_scope != "*"
                and fnmatch.fnmatchcase(path, entry_scope)
            ):
                return status
        return None

    def matching(self, needle: str) -> tuple[str, str] | None:
        """First entry whose scope names the needle (stem search for absent rows)."""
        for entry_scope, status in self.entries:
            if needle in entry_scope:
                return entry_scope, status
        return None

    def line_for(self, scope: str) -> int | None:
        marker = f'"{scope}"'
        for number, line in enumerate(self.manifest_text.splitlines(), start=1):
            if marker in line:
                return number
        return None


def load_coverage(bundle_root: Path, snapshot_id: str) -> Coverage:
    manifest_path = bundle_root / MANIFEST_FILENAME
    try:
        text = manifest_path.read_text(encoding="utf-8")
        payload = json.loads(text)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return Coverage(False, (), "")
    if not isinstance(payload, Mapping) or payload.get("snapshot_id") != snapshot_id:
        return Coverage(False, (), text)
    entries: list[tuple[str, str]] = []
    raw = payload.get("coverage")
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, Mapping):
                scope = item.get("scope")
                status = item.get("status")
                if isinstance(scope, str) and isinstance(status, str):
                    entries.append((scope, status))
    return Coverage(True, tuple(entries), text)
