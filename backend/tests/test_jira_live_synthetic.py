"""Module 18A tests: live Jira Cloud synthetic pilot, sync, mapping, and provenance."""

from __future__ import annotations

import sys
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.config import get_settings
from app.connectors.base import ConnectorError
from app.connectors.ingestion import build_live_jira_synthetic_scope, run_connector_ingestion
from app.connectors.jira import JiraLiveConnector
from app.connectors.jira_mapping import (
    compute_synthetic_jira_content_hash,
    expand_jira_key_aliases,
    load_jira_live_mapping,
    verify_live_issue_synthetic_provenance,
)
from app.generation.evidence_packet import EvidencePacket, EvidencePacketItem
from app.generation.provenance_guard import (
    ProvenanceGuardError,
    validate_synthetic_provenance_for_gemini,
)
from app.main import create_app
from app.retrieval.pipeline import _run_exact_jira_sql
from app.storage.models import SourceRecord, SourceRevision
from app.storage.rls import set_rls_context

REPO_ROOT = Path(__file__).resolve().parents[2]


def _make_mock_jira_transport(
    *,
    fail_with_status: int | None = None,
    rate_limit_once: bool = False,
    wrong_project: bool = False,
    modified_comment: bool = False,
) -> tuple[httpx.MockTransport, dict[str, int]]:
    calls = {"search": 0, "comment": 0, "changelog": 0}
    mapping = load_jira_live_mapping()
    p1_id = mapping["mappings"]["PAY-104"]["live_id"]
    p2_id = mapping["mappings"]["PAY-105"]["live_id"]

    def _handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if fail_with_status is not None:
            return httpx.Response(fail_with_status, json={"errorMessages": ["Auth/Server error"]})

        if path.endswith("/rest/api/3/search/jql"):
            calls["search"] += 1
            if rate_limit_once and calls["search"] == 1:
                return httpx.Response(
                    429, headers={"Retry-After": "0"}, json={"message": "Rate limit"}
                )
            token = request.url.params.get("nextPageToken")
            if not token:
                return httpx.Response(
                    200,
                    json={
                        "issues": [
                            {
                                "id": p1_id,
                                "key": "PAY-1",
                                "fields": {
                                    "project": {"key": "SEC" if wrong_project else "PAY"},
                                    "summary": "Integrate Merchant Payment Gateway v2",
                                    "status": {"name": "In Progress"},
                                    "priority": {"name": "High"},
                                    "duedate": "2026-11-27",
                                    "updated": "2026-12-10T08:00:00.000+0000",
                                    "labels": ["sarathi-synthetic", "sarathi-fixture-PAY-104"],
                                    "description": {
                                        "type": "doc",
                                        "version": 1,
                                        "content": [
                                            {
                                                "type": "paragraph",
                                                "content": [
                                                    {"type": "text", "text": "Gateway v2 work"}
                                                ],
                                            }
                                        ],
                                    },
                                    "issuelinks": [
                                        {
                                            "type": {"name": "Blocks"},
                                            "inwardIssue": {"key": "PAY-2"},
                                        }
                                    ],
                                },
                            }
                        ],
                        "nextPageToken": "page-2-token",
                    },
                )
            return httpx.Response(
                200,
                json={
                    "issues": [
                        {
                            "id": p2_id,
                            "key": "PAY-2",
                            "fields": {
                                "project": {"key": "PAY"},
                                "summary": "Checkout Idempotency Header Support",
                                "status": {"name": "In Review"},
                                "priority": {"name": "High"},
                                "duedate": "2026-11-27",
                                "updated": "2026-12-10T08:05:00.000+0000",
                                "labels": ["sarathi-synthetic", "sarathi-fixture-PAY-105"],
                                "description": None,
                                "issuelinks": [],
                            },
                        }
                    ]
                },
            )

        if "/comment" in path:
            calls["comment"] += 1
            body_text = (
                "Unauthorized manual comment"
                if modified_comment
                else "[sarathi-comment:C-104-1] Priya Nair (QA): Waiting on sandbox."
            )
            return httpx.Response(
                200,
                json={
                    "total": 1,
                    "comments": [
                        {
                            "id": "10001",
                            "author": {"displayName": "Jira User"},
                            "created": "2026-12-10T08:00:00.000+0000",
                            "body": {
                                "type": "doc",
                                "version": 1,
                                "content": [
                                    {
                                        "type": "paragraph",
                                        "content": [{"type": "text", "text": body_text}],
                                    }
                                ],
                            },
                        }
                    ],
                },
            )

        if "/changelog" in path:
            calls["changelog"] += 1
            return httpx.Response(
                200,
                json={
                    "isLast": True,
                    "values": [
                        {
                            "id": "20001",
                            "author": {"displayName": "Jira User"},
                            "created": "2026-12-10T08:01:00.000+0000",
                            "items": [
                                {
                                    "field": "status",
                                    "fromString": "To Do",
                                    "toString": "In Progress",
                                }
                            ],
                        }
                    ],
                },
            )
        return httpx.Response(404, json={})

    return httpx.MockTransport(_handler), calls


def test_fixture_to_live_mapping_and_provenance_quarantine() -> None:
    """Verify PAY-104 <-> PAY-1 alias resolution and strict synthetic provenance quarantine."""
    aliases = expand_jira_key_aliases("demo-payment", ("PAY-104",))
    assert aliases == ("PAY-104", "PAY-1")
    rev_aliases = expand_jira_key_aliases("demo-payment", ("PAY-1",))
    assert rev_aliases == ("PAY-1", "PAY-104")

    mapping = load_jira_live_mapping()
    p1_id = mapping["mappings"]["PAY-104"]["live_id"]
    ok, status_ok, fkey = verify_live_issue_synthetic_provenance(
        live_key="PAY-1",
        live_id=p1_id,
        labels=["sarathi-synthetic", "sarathi-fixture-PAY-104"],
        summary="Integrate Merchant Payment Gateway v2",
        status="In Progress",
        priority="High",
        due_date="2026-11-27",
        description_text="Gateway v2",
        comments=[{"body": "[sarathi-comment:C-104-1] Waiting on sandbox"}],
        mapping_doc=mapping,
    )
    assert ok is True
    assert status_ok == "verified_synthetic_pilot"
    assert fkey == "PAY-104"

    # Label alone with unverified comment must quarantine
    bad_ok, bad_status, _ = verify_live_issue_synthetic_provenance(
        live_key="PAY-1",
        live_id=p1_id,
        labels=["sarathi-synthetic", "sarathi-fixture-PAY-104"],
        summary="Integrate Merchant Payment Gateway v2",
        status="In Progress",
        priority="High",
        due_date="2026-11-27",
        description_text="Gateway v2",
        comments=[{"body": "Manual unverified confidential note"}],
        mapping_doc=mapping,
    )
    assert bad_ok is False
    assert bad_status == "quarantined_unverified_comment"

    # Modified content hash mismatch must quarantine
    h = compute_synthetic_jira_content_hash(
        summary="Approved",
        status="In Progress",
        priority="High",
        due_date="2026-11-27",
        description_text="Desc",
        comments=[],
    )
    mod_ok, mod_status, _ = verify_live_issue_synthetic_provenance(
        live_key="PAY-1",
        live_id=p1_id,
        labels=["sarathi-synthetic", "sarathi-fixture-PAY-104"],
        summary="Tampered Summary",
        status="In Progress",
        priority="High",
        due_date="2026-11-27",
        description_text="Desc",
        comments=[],
        mapping_doc=mapping,
        approved_content_hashes={h},
    )
    assert mod_ok is False
    assert mod_status == "quarantined_modified_content"


def test_jira_live_connector_pagination_rate_limit_jql_and_errors() -> None:
    """Verify pagination, 429 Retry-After, unauthorized project rejection, and 401/403."""
    transport, calls = _make_mock_jira_transport(rate_limit_once=True)
    with httpx.Client(transport=transport) as client:
        conn = JiraLiveConnector(
            base_url="https://api.atlassian.com/ex/jira/test-cloud",
            browse_base_url="https://nithesraa006-1796886487744.atlassian.net",
            approved_project_key="PAY",
            mode="live_synthetic",
            client=client,
        )
        res = conn.fetch(
            {
                "workspace_id": "demo-payment",
                "access_scope_key": "payment-reader",
                "project_key": "PAY",
            }
        )
    assert len(res.records) == 2
    assert calls["search"] == 3  # 1x 429 + 2 pages
    assert res.authoritative_snapshot is True
    expected_url = "https://nithesraa006-1796886487744.atlassian.net/browse/PAY-1"
    assert res.records[0].origin_url == expected_url
    assert res.records[0].is_synthetic is True

    # Unauthorized JQL scope rejection
    with pytest.raises(ConnectorError, match="approved project"):
        conn.fetch(
            {
                "workspace_id": "demo-payment",
                "access_scope_key": "payment-reader",
                "jql": "project = SECRET",
            }
        )

    # Wrong project in response rejected
    t_wrong, _ = _make_mock_jira_transport(wrong_project=True)
    with httpx.Client(transport=t_wrong) as client:
        conn_wrong = JiraLiveConnector(
            base_url="https://api.atlassian.com/ex/jira/test-cloud",
            approved_project_key="PAY",
            mode="live_synthetic",
            client=client,
        )
        with pytest.raises(ConnectorError, match="Unauthorized Jira project"):
            conn_wrong.fetch({"workspace_id": "demo-payment", "access_scope_key": "payment-reader"})

    # 401 invalid credentials raises ConnectorError safely
    t_401, _ = _make_mock_jira_transport(fail_with_status=401)
    with httpx.Client(transport=t_401) as client:
        conn_401 = JiraLiveConnector(
            base_url="https://api.atlassian.com/ex/jira/test-cloud",
            approved_project_key="PAY",
            mode="live_synthetic",
            client=client,
        )
        with pytest.raises(ConnectorError):
            conn_401.fetch({"workspace_id": "demo-payment", "access_scope_key": "payment-reader"})


@pytest.mark.integration
def test_live_jira_sync_alias_lookup_quarantine_and_live_read_only_check() -> None:
    """Verify live PAY read-only auth, idempotent seeding dry-run, and Gemini quarantine."""
    settings = get_settings()
    if not (settings.jira_cloud_id and settings.jira_user_email and settings.jira_read_token):
        pytest.skip("Jira read credentials not configured in .env")

    # 1. Real read-only Jira Cloud check + idempotent seeding dry-run
    connector, scope = build_live_jira_synthetic_scope(settings, "demo-payment")
    live_res = connector.fetch(scope)
    assert len(live_res.records) == 9
    assert all(r.project_key == "PAY" for r in live_res.records)
    url_prefix = "https://nithesraa006-1796886487744.atlassian.net/browse/PAY-"
    assert all(r.origin_url and r.origin_url.startswith(url_prefix) for r in live_res.records)

    # Verify idempotent dry-run script reports 0 new creates
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    import seed_jira_synthetic

    dry = seed_jira_synthetic.plan_and_seed(
        fixture_path=seed_jira_synthetic.DEFAULT_FIXTURE,
        mapping_path=seed_jira_synthetic.DEFAULT_MAPPING,
        apply=False,
    )
    assert dry["existing_issue_count"] == 9
    assert all(item["action"] == "skip_existing" for item in dry["planned_issues"])
    assert all(lnk["action"] == "skip_existing" for lnk in dry["planned_links"])

    # 2. Test quarantined live record blocks Gemini (0 calls) + exact lookup alias in DB
    app = create_app(settings)
    SessionLocal = sessionmaker(bind=app.state.engine, autoflush=False, expire_on_commit=False)

    # Check exact SQL lookup for PAY-104 alias expansion works cleanly
    with SessionLocal() as s:
        with s.begin():
            set_rls_context(s, "demo-payment", ("payment-reader",))
            exact = _run_exact_jira_sql(
                s,
                workspace_id="demo-payment",
                scope_keys=("payment-reader",),
                issue_keys=("PAY-104",),
                is_count_query=False,
            )
            assert len(exact) >= 1

    # Quarantined record test via MockTransport
    t_bad, _ = _make_mock_jira_transport(modified_comment=True)
    with httpx.Client(transport=t_bad) as client:
        bad_conn = JiraLiveConnector(
            base_url="https://api.atlassian.com/ex/jira/test-cloud",
            approved_project_key="PAY",
            mode="live_synthetic",
            client=client,
        )
        bad_res = bad_conn.fetch(
            {"workspace_id": "demo-payment", "access_scope_key": "payment-reader"}
        )
        assert bad_res.records[0].is_synthetic is False

    # Verify provenance guard blocks a non-synthetic revision with 0 LLM calls
    with SessionLocal() as s:
        with s.begin():
            set_rls_context(s, "demo-payment", ("payment-reader",))
            rec = s.execute(
                select(SourceRecord).where(
                    SourceRecord.workspace_id == "demo-payment",
                    SourceRecord.source_type == "jira",
                    SourceRecord.is_deleted.is_(False),
                )
            ).scalars().first()
            assert rec is not None and rec.current_revision_id is not None
            rev = s.get(SourceRevision, rec.current_revision_id)
            assert rev is not None
            orig_payload = dict(rev.raw_payload)
            rev.raw_payload = {**orig_payload, "is_synthetic": False}
            s.flush()
            pkt = EvidencePacket(
                workspace_id="demo-payment",
                items=(
                    EvidencePacketItem(
                        evidence_id="E1",
                        source_type="jira",
                        record_id=rec.id,
                        revision_id=rev.id,
                        chunk_id=None,
                        project_key="PAY",
                        issue_keys=("PAY-1",),
                        title=rec.title,
                        excerpt="Unverified Jira edit",
                        timestamp=None,
                        source_locator={"issue_key": "PAY-1"},
                        origin_url=rec.origin_url or "PAY-1",
                        verification_state="quarantined_unverified",
                    ),
                )
            )
            try:
                with pytest.raises(ProvenanceGuardError, match="Non-synthetic"):
                    validate_synthetic_provenance_for_gemini(
                        s,
                        settings=settings,
                        workspace_id="demo-payment",
                        question="What is the current status of PAY-104?",
                        packet=pkt,
                    )
            finally:
                rev.raw_payload = orig_payload


@pytest.mark.integration
def test_incremental_watermark_incomplete_scan_safety_and_rls_isolation() -> None:
    """Verify incremental JQL watermark, failed-scan preservation, and RLS isolation."""
    t_inc, _ = _make_mock_jira_transport()
    with httpx.Client(transport=t_inc) as client:
        conn = JiraLiveConnector(
            base_url="https://api.atlassian.com/ex/jira/test-cloud",
            approved_project_key="PAY",
            mode="live_synthetic",
            client=client,
        )
        inc_res = conn.fetch(
            {
                "workspace_id": "demo-payment",
                "access_scope_key": "payment-reader",
                "since_updated": "2026-12-10 08:00",
            }
        )
    assert inc_res.authoritative_snapshot is False
    assert 'updated >= "2026-12-10 08:00"' in inc_res.sync_metadata["jql"]
    assert inc_res.next_cursor == "2026-12-10T08:05:00.000+0000"

    settings = get_settings()
    app = create_app(settings)
    SessionLocal = sessionmaker(bind=app.state.engine, autoflush=False, expire_on_commit=False)

    # Failed scan must NOT delete existing active Jira records
    t_fail, _ = _make_mock_jira_transport(fail_with_status=503)
    with httpx.Client(transport=t_fail) as client:
        fail_conn = JiraLiveConnector(
            base_url="https://api.atlassian.com/ex/jira/test-cloud",
            approved_project_key="PAY",
            mode="live_synthetic",
            client=client,
        )
        with pytest.raises(ConnectorError):
            run_connector_ingestion(
                SessionLocal,
                workspace_id="demo-payment",
                scope_keys=("payment-reader",),
                connector=fail_conn,
                scope={"workspace_id": "demo-payment", "access_scope_key": "payment-reader"},
            )

    with SessionLocal() as s:
        with s.begin():
            set_rls_context(s, "demo-payment", ("payment-reader",))
            active_jira = (
                s.execute(
                    select(SourceRecord).where(
                        SourceRecord.workspace_id == "demo-payment",
                        SourceRecord.source_type == "jira",
                        SourceRecord.is_deleted.is_(False),
                    )
                )
                .scalars()
                .all()
            )
            assert len(active_jira) == 9

        # RLS isolation: demo-restricted cannot see demo-payment Jira records
        with s.begin():
            set_rls_context(s, "demo-restricted", ("restricted-reader",))
            leaked = (
                s.execute(
                    select(SourceRecord).where(
                        SourceRecord.workspace_id == "demo-payment",
                        SourceRecord.source_type == "jira",
                    )
                )
                .scalars()
                .all()
            )
            assert leaked == []
