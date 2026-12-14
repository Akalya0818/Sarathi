"""Jira JSON & Jira Cloud REST v3 read-only ingestion adapters."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx

from app.connectors.base import (
    MAX_SOURCE_FILE_BYTES,
    BaseConnector,
    ConnectorError,
    ConnectorResult,
    DeliveryEventInput,
    JiraSnapshotInput,
    NormalizedRecordInput,
    request_with_retry,
    safe_read_utf8,
)
from app.connectors.jira_mapping import (
    load_jira_live_mapping,
    verify_live_issue_synthetic_provenance,
)
from app.normalization.parsers import adf_to_text, parse_iso_datetime
from app.storage.ids import sha256_text


def _normalize_jira_issue(
    *,
    workspace_id: str,
    access_scope_key: str,
    issue: dict[str, Any],
    is_synthetic: bool,
) -> NormalizedRecordInput:
    issue_key = str(issue.get("issue_key") or "").strip()
    if not issue_key:
        raise ConnectorError("Jira issue missing issue_key")

    project_key = str(issue.get("project_key") or issue_key.split("-")[0])
    summary = str(issue.get("summary") or "")
    status = str(issue.get("status") or "Unknown")
    priority = issue.get("priority")
    assignee = issue.get("assignee")
    due_date = parse_iso_datetime(issue.get("due_date"))
    updated_at = parse_iso_datetime(issue.get("updated_at"))

    if "description_adf" in issue and issue["description_adf"] is not None:
        desc_text = adf_to_text(issue["description_adf"])
    else:
        desc_text = str(issue.get("description_text") or "")

    links = issue.get("issue_links") or []
    link_lines = [
        f"- {lnk.get('type', 'relates to')} {lnk.get('target_key', '')}".strip()
        for lnk in links
    ]

    comments = issue.get("comments") or []
    changelog = issue.get("changelog") or []

    events: list[DeliveryEventInput] = []
    comment_lines: list[str] = []
    for c in comments:
        c_time = parse_iso_datetime(c.get("created_at"))
        c_author = c.get("author")
        c_body = str(c.get("body") or "")
        comment_lines.append(f"[{c.get('created_at', '')}] {c_author}: {c_body}")
        if c_time is not None:
            events.append(
                DeliveryEventInput(
                    issue_key=issue_key,
                    event_type="comment",
                    actor=c_author,
                    summary=c_body,
                    event_time=c_time,
                    event_metadata={"comment_id": c.get("comment_id")},
                )
            )

    changelog_lines: list[str] = []
    for chg in changelog:
        chg_time = parse_iso_datetime(chg.get("created_at"))
        field_name = str(chg.get("field") or "field")
        from_val = str(chg.get("from_value") or "")
        to_val = str(chg.get("to_value") or "")
        msg = f"{field_name}: {from_val} -> {to_val}"
        changelog_lines.append(f"[{chg.get('created_at', '')}] {chg.get('author')}: {msg}")
        if chg_time is not None:
            events.append(
                DeliveryEventInput(
                    issue_key=issue_key,
                    event_type="changelog",
                    actor=chg.get("author"),
                    summary=msg,
                    event_time=chg_time,
                    event_metadata={
                        "event_id": chg.get("event_id"),
                        "field": field_name,
                        "from_value": from_val,
                        "to_value": to_val,
                    },
                )
            )

    sections = [
        f"Issue: {issue_key} — {summary}",
        f"Status: {status} | Priority: {priority or 'Unspecified'} | "
        f"Assignee: {assignee or 'Unassigned'} | Due: {issue.get('due_date') or 'None'}",
    ]
    if desc_text:
        sections.append(f"Description:\n{desc_text}")
    if link_lines:
        sections.append("Links:\n" + "\n".join(link_lines))
    if comment_lines:
        sections.append("Comments:\n" + "\n".join(comment_lines))
    if changelog_lines:
        sections.append("Changelog:\n" + "\n".join(changelog_lines))

    normalized_text = "\n\n".join(sections)
    version_hash = sha256_text(json.dumps(issue, sort_keys=True, ensure_ascii=False))
    origin_url = issue.get("origin_url")

    return NormalizedRecordInput(
        workspace_id=workspace_id,
        source_type="jira",
        external_id=issue_key,
        project_key=project_key,
        title=f"{issue_key}: {summary}",
        access_scope_key=access_scope_key,
        version_hash=version_hash,
        raw_payload={**issue, "is_synthetic": is_synthetic},
        normalized_text=normalized_text,
        origin_url=origin_url,
        event_time=updated_at,
        is_synthetic=is_synthetic,
        jira_snapshot=JiraSnapshotInput(
            issue_key=issue_key,
            project_key=project_key,
            summary=summary,
            status=status,
            priority=priority,
            assignee=assignee,
            due_date=due_date,
        ),
        delivery_events=tuple(sorted(events, key=lambda e: e.event_time)),
    )


class JiraFixtureConnector(BaseConnector):
    """Ingest Jira issues from structured JSON fixture/export."""

    source_type = "jira"
    mode = "fixture"

    def __init__(self, is_builtin_fixture: bool = True, max_bytes: int = MAX_SOURCE_FILE_BYTES):
        self.is_builtin_fixture = is_builtin_fixture
        self.max_bytes = max_bytes

    def fetch(self, scope: dict[str, Any], cursor: str | None = None) -> ConnectorResult:
        """Load issues.json from scope['file_path']."""
        workspace_id = str(scope["workspace_id"])
        access_scope_key = str(scope["access_scope_key"])
        file_path = Path(scope["file_path"])
        allowed_root = Path(scope.get("allowed_root", file_path.parent))

        raw_str = safe_read_utf8(file_path, allowed_root, max_bytes=self.max_bytes)
        try:
            payload = json.loads(raw_str)
        except json.JSONDecodeError as exc:
            raise ConnectorError(f"Malformed Jira JSON in {file_path.name}: {exc}") from exc

        if not isinstance(payload, dict) or not isinstance(payload.get("issues"), list):
            raise ConnectorError("Jira JSON must be an object with an 'issues' list")

        records = tuple(
            _normalize_jira_issue(
                workspace_id=workspace_id,
                access_scope_key=access_scope_key,
                issue=issue,
                is_synthetic=self.is_builtin_fixture,
            )
            for issue in payload["issues"]
        )
        return ConnectorResult(
            records=records,
            next_cursor=None,
            sync_metadata={
                "mode": self.mode,
                "as_of": payload.get("as_of"),
                "issue_count": len(records),
            },
            authoritative_snapshot=True,
        )


class JiraLiveConnector(BaseConnector):
    """Read-only Jira Cloud REST v3 connector (scoped gateway + incremental + provenance)."""

    source_type = "jira"

    def __init__(
        self,
        base_url: str,
        auth_header: str | None = None,
        client: httpx.Client | None = None,
        *,
        browse_base_url: str | None = None,
        approved_project_key: str | None = None,
        mode: str = "live_unverified",
        mapping_doc: dict[str, Any] | None = None,
        approved_content_hashes: set[str] | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.browse_base_url = (browse_base_url or base_url).rstrip("/")
        self.auth_header = auth_header
        self._client = client
        self.approved_project_key = approved_project_key
        self.mode = mode
        self._mapping_doc = mapping_doc if mapping_doc is not None else (
            load_jira_live_mapping() if mode == "live_synthetic" else {}
        )
        self._approved_content_hashes = approved_content_hashes

    def _paginate_issue_comments(
        self, client: httpx.Client, headers: dict[str, str], issue_key: str
    ) -> list[dict[str, Any]]:
        comments: list[dict[str, Any]] = []
        start_at = 0
        while True:
            resp = request_with_retry(
                client,
                "GET",
                f"{self.base_url}/rest/api/3/issue/{issue_key}/comment",
                headers=headers,
                params={"startAt": start_at, "maxResults": 50},
            )
            data = resp.json()
            batch = data.get("comments") or []
            for c in batch:
                body_raw = c.get("body")
                body_text = (
                    adf_to_text(body_raw)
                    if isinstance(body_raw, dict)
                    else str(body_raw or "")
                )
                author_obj = c.get("author") or {}
                comments.append(
                    {
                        "comment_id": str(c.get("id") or ""),
                        "author": author_obj.get("displayName") or "Jira User",
                        "created_at": c.get("updated") or c.get("created"),
                        "body": body_text,
                    }
                )
            total = int(data.get("total", len(comments)))
            start_at += len(batch)
            if not batch or start_at >= total:
                break
        return comments

    def _paginate_issue_changelog(
        self, client: httpx.Client, headers: dict[str, str], issue_key: str
    ) -> list[dict[str, Any]]:
        events: list[dict[str, Any]] = []
        start_at = 0
        while True:
            resp = request_with_retry(
                client,
                "GET",
                f"{self.base_url}/rest/api/3/issue/{issue_key}/changelog",
                headers=headers,
                params={"startAt": start_at, "maxResults": 50},
            )
            data = resp.json()
            values = data.get("values") or []
            for hist in values:
                author_obj = hist.get("author") or {}
                actor = author_obj.get("displayName") or "Jira User"
                created = hist.get("created")
                for idx, item in enumerate(hist.get("items") or []):
                    events.append(
                        {
                            "event_id": f"{hist.get('id', '')}-{idx}",
                            "author": actor,
                            "created_at": created,
                            "field": item.get("field"),
                            "from_value": item.get("fromString") or "",
                            "to_value": item.get("toString") or "",
                        }
                    )
            if data.get("isLast", True) or not values:
                break
            start_at += len(values)
        return events

    def fetch(self, scope: dict[str, Any], cursor: str | None = None) -> ConnectorResult:
        """Query /rest/api/3/search/jql with bounded pagination, 429 retry, and provenance."""
        workspace_id = str(scope["workspace_id"])
        access_scope_key = str(scope["access_scope_key"])
        approved_proj = self.approved_project_key or scope.get("project_key")
        since_updated = scope.get("since_updated")
        if approved_proj:
            base_jql = f"project = {approved_proj}"
            if since_updated:
                base_jql += f' AND updated >= "{since_updated}"'
            jql = f"{base_jql} ORDER BY updated ASC"
        else:
            jql = str(scope.get("jql", "ORDER BY updated DESC"))

        # Reject caller JQL that attempts to query outside approved_project_key
        if approved_proj and "jql" in scope:
            raw_jql = str(scope["jql"])
            has_proj = (
                f"project = {approved_proj}" in raw_jql
                or f"project={approved_proj}" in raw_jql
            )
            if not has_proj:
                raise ConnectorError(f"JQL must be scoped to approved project '{approved_proj}'")
            jql = raw_jql

        headers = {"Accept": "application/json"}
        if self.auth_header:
            headers["Authorization"] = self.auth_header

        own_client = self._client is None
        client = self._client or httpx.Client(timeout=20.0)
        issues: list[dict[str, Any]] = []
        seen_keys: set[str] = set()
        next_token = cursor
        max_updated: str | None = None
        fetch_details = bool(scope.get("fetch_details", self.mode == "live_synthetic"))
        try:
            for _ in range(10):
                params: dict[str, Any] = {
                    "jql": jql,
                    "maxResults": 50,
                    "fields": (
                        "project,summary,status,priority,assignee,"
                        "duedate,updated,description,labels,issuelinks"
                    ),
                }
                if next_token:
                    params["nextPageToken"] = next_token
                resp = request_with_retry(
                    client,
                    "GET",
                    f"{self.base_url}/rest/api/3/search/jql",
                    headers=headers,
                    params=params,
                )
                data = resp.json()
                for raw_issue in data.get("issues", []):
                    key = str(raw_issue.get("key") or "")
                    if not key or key in seen_keys:
                        continue
                    seen_keys.add(key)
                    fields = raw_issue.get("fields") or {}
                    proj_key = (fields.get("project") or {}).get("key") or (approved_proj or "PAY")
                    if approved_proj and proj_key != approved_proj:
                        raise ConnectorError(
                            f"Unauthorized Jira project '{proj_key}' "
                            f"(expected '{approved_proj}')"
                        )

                    issue_links: list[dict[str, str]] = []
                    for lnk in fields.get("issuelinks") or []:
                        ltype = (lnk.get("type") or {}).get("name", "relates to")
                        if lnk.get("inwardIssue"):
                            issue_links.append(
                                {
                                    "type": "blocks" if ltype == "Blocks" else ltype,
                                    "target_key": lnk["inwardIssue"]["key"],
                                }
                            )
                        elif lnk.get("outwardIssue"):
                            issue_links.append(
                                {
                                    "type": "is blocked by" if ltype == "Blocks" else ltype,
                                    "target_key": lnk["outwardIssue"]["key"],
                                }
                            )

                    comments = (
                        self._paginate_issue_comments(client, headers, key)
                        if fetch_details
                        else []
                    )
                    changelog = (
                        self._paginate_issue_changelog(client, headers, key)
                        if fetch_details
                        else []
                    )
                    desc_adf = fields.get("description")
                    desc_text = (
                        adf_to_text(desc_adf)
                        if isinstance(desc_adf, dict)
                        else str(desc_adf or "")
                    )
                    updated_val = fields.get("updated")
                    if updated_val and (max_updated is None or str(updated_val) > max_updated):
                        max_updated = str(updated_val)

                    # Never store personal Jira accountId/emailAddress; use mapping or label
                    labels = list(fields.get("labels") or [])
                    is_syn = False
                    prov_status = "live_unverified"
                    fixture_key = None
                    if self.mode == "live_synthetic":
                        status_name = str((fields.get("status") or {}).get("name") or "Unknown")
                        is_syn, prov_status, fixture_key = verify_live_issue_synthetic_provenance(
                            live_key=key,
                            live_id=str(raw_issue.get("id") or ""),
                            labels=labels,
                            summary=str(fields.get("summary") or ""),
                            status=status_name,
                            priority=(fields.get("priority") or {}).get("name"),
                            due_date=fields.get("duedate"),
                            description_text=desc_text,
                            comments=comments,
                            mapping_doc=self._mapping_doc,
                            approved_content_hashes=self._approved_content_hashes,
                        )

                    mapped = (self._mapping_doc.get("mappings") or {}).get(
                        fixture_key or "", {}
                    )
                    fallback_assignee = (
                        (fields.get("assignee") or {}).get("displayName")
                        if self.mode != "live_synthetic"
                        else None
                    )
                    recorded_assignee = mapped.get("recorded_assignee") or fallback_assignee
                    issues.append(
                        {
                            "issue_key": key,
                            "live_id": str(raw_issue.get("id") or ""),
                            "fixture_key": fixture_key,
                            "project_key": proj_key,
                            "summary": fields.get("summary", ""),
                            "status": (fields.get("status") or {}).get("name", "Unknown"),
                            "priority": (fields.get("priority") or {}).get("name"),
                            "assignee": recorded_assignee,
                            "due_date": fields.get("duedate"),
                            "updated_at": updated_val,
                            "description_adf": desc_adf,
                            "issue_links": issue_links,
                            "comments": comments,
                            "changelog": changelog,
                            "labels": labels,
                            "provenance_status": prov_status,
                            "origin_url": f"{self.browse_base_url}/browse/{key}",
                            "is_synthetic_verified": is_syn,
                        }
                    )
                next_token = data.get("nextPageToken")
                if not next_token:
                    break
        finally:
            if own_client:
                client.close()

        records = tuple(
            _normalize_jira_issue(
                workspace_id=workspace_id,
                access_scope_key=access_scope_key,
                issue=item,
                is_synthetic=bool(item.get("is_synthetic_verified", False)),
            )
            for item in issues
        )
        is_full_scan = since_updated is None and cursor is None and next_token is None
        return ConnectorResult(
            records=records,
            next_cursor=next_token or max_updated,
            sync_metadata={
                "mode": self.mode,
                "jql": jql,
                "issue_count": len(records),
                "watermark": max_updated,
                "quarantined_count": sum(1 for r in records if not r.is_synthetic),
            },
            authoritative_snapshot=is_full_scan,
        )
