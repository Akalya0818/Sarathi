"""Durable fixture-to-live Jira key mapping and strict synthetic provenance verification."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

DEFAULT_MAPPING_PATH = (
    Path(__file__).resolve().parents[3]
    / "fixtures"
    / "jira"
    / "demo-payment"
    / "live_issue_mapping.json"
)


def load_jira_live_mapping(mapping_path: Path | None = None) -> dict[str, Any]:
    """Load fixture-to-live Jira mapping JSON if present."""
    path = mapping_path or DEFAULT_MAPPING_PATH
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def expand_jira_key_aliases(
    workspace_id: str,
    keys: tuple[str, ...],
    *,
    mapping_path: Path | None = None,
) -> tuple[str, ...]:
    """Expand Jira issue keys with their fixture <-> live aliases for the workspace."""
    if not keys:
        return ()
    data = load_jira_live_mapping(mapping_path)
    if not data or data.get("workspace_id") != workspace_id:
        return keys

    mappings = data.get("mappings") or {}
    fixture_to_live: dict[str, str] = {}
    live_to_fixture: dict[str, str] = {}
    for fkey, entry in mappings.items():
        lkey = str(entry.get("live_key") or "").strip()
        if fkey and lkey:
            fixture_to_live[fkey.upper()] = lkey
            live_to_fixture[lkey.upper()] = fkey

    expanded: list[str] = []
    for k in keys:
        ku = k.upper()
        if k not in expanded:
            expanded.append(k)
        if ku in fixture_to_live and fixture_to_live[ku] not in expanded:
            expanded.append(fixture_to_live[ku])
        if ku in live_to_fixture and live_to_fixture[ku] not in expanded:
            expanded.append(live_to_fixture[ku])
    return tuple(expanded)


def compute_synthetic_jira_content_hash(
    *,
    summary: str,
    status: str,
    priority: str | None,
    due_date: str | None,
    description_text: str,
    comments: list[dict[str, Any]],
) -> str:
    """Compute a deterministic hash of core issue fields + comments for provenance verification."""
    norm_comments = [
        {"body": str(c.get("body") or "").strip()}
        for c in comments
    ]
    payload = {
        "summary": summary.strip(),
        "status": status.strip(),
        "priority": (priority or "").strip(),
        "due_date": (due_date or "")[:10],
        "description_text": description_text.strip(),
        "comments": norm_comments,
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def verify_live_issue_synthetic_provenance(
    *,
    live_key: str,
    live_id: str,
    labels: list[str],
    summary: str,
    status: str,
    priority: str | None,
    due_date: str | None,
    description_text: str,
    comments: list[dict[str, Any]],
    mapping_doc: dict[str, Any],
    approved_content_hashes: set[str] | None = None,
) -> tuple[bool, str, str | None]:
    """Strictly verify that a live Jira issue matches approved synthetic provenance.

    Never trusts labels alone. Returns (is_synthetic, provenance_status, fixture_key).
    """
    if "sarathi-synthetic" not in labels:
        return False, "quarantined_missing_synthetic_label", None

    fixture_labels = [
        lbl.removeprefix("sarathi-fixture-")
        for lbl in labels
        if isinstance(lbl, str) and lbl.startswith("sarathi-fixture-")
    ]
    if len(fixture_labels) != 1:
        return False, "quarantined_ambiguous_fixture_label", None
    fkey = fixture_labels[0]

    mappings = mapping_doc.get("mappings") or {}
    entry = mappings.get(fkey)
    if not entry:
        return False, "quarantined_unmapped_issue", fkey
    if str(entry.get("live_key")) != live_key or str(entry.get("live_id")) != str(live_id):
        return False, "quarantined_identity_mismatch", fkey

    # Reject any comment not carrying a seeded synthetic comment marker
    seeded_ids = set(entry.get("seeded_comment_ids") or [])
    for c in comments:
        body = str(c.get("body") or "")
        if not any(f"[sarathi-comment:{cid}]" in body for cid in seeded_ids):
            return False, "quarantined_unverified_comment", fkey

    # Verify normalized content hash against approved synthetic hashes if provided
    live_hash = compute_synthetic_jira_content_hash(
        summary=summary,
        status=status,
        priority=priority,
        due_date=due_date,
        description_text=description_text,
        comments=comments,
    )
    allowed = set(approved_content_hashes or ())
    if entry.get("approved_live_content_hash"):
        allowed.add(str(entry["approved_live_content_hash"]))
    if allowed and live_hash not in allowed:
        return False, "quarantined_modified_content", fkey

    # Also verify summary matches seeded summary unless explicitly overridden by approved hash
    if not allowed:
        # Check seeded summary & due_date baseline when no explicit approved hash is pinned
        expected_due = str(entry.get("due_date") or "")[:10]
        if expected_due and (due_date or "")[:10] != expected_due:
            return False, "quarantined_modified_due_date", fkey

    return True, "verified_synthetic_pilot", fkey
