"""Durable GitHub synthetic document mapping and strict content-hash provenance."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

DEFAULT_GITHUB_MAPPING_PATH = (
    Path(__file__).resolve().parents[3]
    / "fixtures"
    / "github"
    / "demo-payment"
    / "live_doc_mapping.json"
)


def load_github_live_mapping(mapping_path: Path | None = None) -> dict[str, Any]:
    """Load live_doc_mapping.json if present."""
    path = mapping_path or DEFAULT_GITHUB_MAPPING_PATH
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def verify_live_github_synthetic_provenance(
    *,
    repository: str,
    file_path: str,
    raw_markdown: str,
    mapping_doc: dict[str, Any],
    approved_sha256_by_path: dict[str, str] | None = None,
) -> tuple[bool, str]:
    """Verify live GitHub Markdown matches approved synthetic SHA-256 hashes (fail-closed)."""
    expected_repo = str(mapping_doc.get("repository") or "").strip()
    if expected_repo and repository != expected_repo:
        return False, "quarantined_repository_mismatch"

    content_hash = hashlib.sha256(raw_markdown.encode("utf-8")).hexdigest()
    if approved_sha256_by_path and file_path in approved_sha256_by_path:
        if content_hash == approved_sha256_by_path[file_path]:
            return True, "verified_synthetic_pilot"
        return False, "quarantined_modified_content"

    mappings = mapping_doc.get("mappings") or {}
    entry = mappings.get(file_path)
    if not entry:
        return False, "quarantined_unmapped_file"

    if content_hash == str(entry.get("approved_sha256") or ""):
        return True, "verified_synthetic_pilot"
    return False, "quarantined_modified_content"
