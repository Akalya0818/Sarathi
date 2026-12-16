"""Module 18B tests: live GitHub synthetic pilot, commit-pinned sync, and provenance."""

from __future__ import annotations

import base64
import json
import sys
import uuid
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.chunking.service import chunk_workspace_records
from app.chunking.token_budget import get_profile_c_budgeter
from app.config import get_settings
from app.connectors.base import ConnectorError
from app.connectors.github import GitHubLiveConnector
from app.connectors.github_mapping import (
    load_github_live_mapping,
    verify_live_github_synthetic_provenance,
)
from app.connectors.ingestion import build_live_github_synthetic_scope, run_connector_ingestion
from app.embeddings.indexing import index_workspace_chunks
from app.embeddings.provider import BgeSmallOnnxProvider
from app.generation.evidence_packet import EvidencePacket, EvidencePacketItem
from app.generation.orchestrator import execute_rag_query, recheck_packet_freshness_and_auth
from app.generation.provenance_guard import (
    ProvenanceGuardError,
    validate_synthetic_provenance_for_gemini,
)
from app.generation.providers import GenerationOutput
from app.main import create_app
from app.retrieval.reranker import MiniLmOnnxReranker
from app.storage.models import Principal, SourceRecord
from app.storage.rls import set_rls_context

REPO_ROOT = Path(__file__).resolve().parents[2]


def _make_mock_github_transport(
    *,
    fail_status: int | None = None,
    rate_limit_once: bool = False,
    truncated_tree: bool = False,
    modified_content: bool = False,
    compare_mode: bool = False,
) -> tuple[httpx.MockTransport, dict[str, int]]:
    calls = {"branch": 0, "tree": 0, "contents": 0, "compare": 0}
    mapping = load_github_live_mapping()
    repo = mapping.get("repository", "Nithesraa/sarathi-payment-demo")
    head_sha = "deadbeef11112222333344445555666677778888"
    tree_sha = "tree111122223333444455556666777788889999"
    checklist = REPO_ROOT / "fixtures" / "github" / "demo-payment" / "docs" / "release-checklist.md"
    sample_md = (
        "# Modified Unauthorized Doc\nSecret note."
        if modified_content
        else checklist.read_text(encoding="utf-8")
    )

    def _handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if fail_status is not None:
            return httpx.Response(fail_status, json={"message": "GitHub API error"})

        if path == f"/repos/{repo}/branches/main":
            calls["branch"] += 1
            if rate_limit_once and calls["branch"] == 1:
                return httpx.Response(
                    429, headers={"Retry-After": "0"}, json={"message": "rate limit"}
                )
            return httpx.Response(
                200,
                json={"commit": {"sha": head_sha, "commit": {"tree": {"sha": tree_sha}}}},
            )

        if path == f"/repos/{repo}/git/trees/{tree_sha}":
            calls["tree"] += 1
            return httpx.Response(
                200,
                json={
                    "truncated": truncated_tree,
                    "tree": [
                        {"path": "docs/release-checklist.md", "type": "blob", "size": 279},
                        {"path": ".env", "type": "blob", "size": 50},
                    ],
                },
            )

        if "/compare/" in path:
            calls["compare"] += 1
            if not compare_mode:
                return httpx.Response(200, json={"files": []})
            return httpx.Response(
                200,
                json={
                    "files": [
                        {
                            "filename": "docs/release-checklist-v2.md",
                            "previous_filename": "docs/release-checklist.md",
                            "status": "renamed",
                        },
                        {"filename": "docs/analytics-export.md", "status": "removed"},
                    ]
                },
            )

        if "/contents/" in path:
            calls["contents"] += 1
            b64 = base64.b64encode(sample_md.encode("utf-8")).decode("ascii")
            return httpx.Response(
                200,
                json={
                    "sha": "blob1234",
                    "size": len(sample_md.encode("utf-8")),
                    "encoding": "base64",
                    "content": b64,
                },
            )

        return httpx.Response(404, json={"message": "Not found"})

    return httpx.MockTransport(_handler), calls


def test_github_provenance_sha256_and_allowlist_controls() -> None:
    """Verify SHA-256 provenance quarantine and repo/branch allowlist enforcement."""
    mapping = load_github_live_mapping()
    repo = mapping["repository"]
    raw_ok = (
        REPO_ROOT / "fixtures" / "github" / "demo-payment" / "docs" / "release-checklist.md"
    ).read_text(encoding="utf-8")

    ok, status_ok = verify_live_github_synthetic_provenance(
        repository=repo,
        file_path="docs/release-checklist.md",
        raw_markdown=raw_ok,
        mapping_doc=mapping,
    )
    assert ok is True and status_ok == "verified_synthetic_pilot"

    bad_ok, bad_status = verify_live_github_synthetic_provenance(
        repository=repo,
        file_path="docs/release-checklist.md",
        raw_markdown=raw_ok + "\nUnapproved edit",
        mapping_doc=mapping,
    )
    assert bad_ok is False and bad_status == "quarantined_modified_content"

    unmapped_ok, unmapped_status = verify_live_github_synthetic_provenance(
        repository=repo,
        file_path="docs/unknown-file.md",
        raw_markdown=raw_ok,
        mapping_doc=mapping,
    )
    assert unmapped_ok is False and unmapped_status == "quarantined_unmapped_file"

    t_ok, calls = _make_mock_github_transport(rate_limit_once=True)
    with httpx.Client(transport=t_ok) as client:
        conn = GitHubLiveConnector(
            approved_repository=repo,
            approved_branch="main",
            mode="live_synthetic",
            mapping_doc=mapping,
            client=client,
        )
        res = conn.fetch(
            {
                "workspace_id": "demo-payment",
                "access_scope_key": "payment-reader",
                "repository": repo,
                "ref": "main",
                "path": "docs",
            }
        )
    assert calls["branch"] == 2  # 1x 429 + 1 success
    assert len(res.records) == 1  # .env filtered out!
    assert res.records[0].origin_url == (
        f"https://github.com/{repo}/blob/deadbeef11112222333344445555666677778888/docs/release-checklist.md"
    )
    assert res.records[0].is_synthetic is True

    # Unauthorized repo / branch rejected
    with pytest.raises(ConnectorError, match="Unauthorized GitHub repository"):
        conn.fetch(
            {
                "workspace_id": "demo-payment",
                "access_scope_key": "payment-reader",
                "repository": "Nithesraa/other-private-repo",
                "ref": "main",
            }
        )
    with pytest.raises(ConnectorError, match="Unauthorized GitHub branch"):
        conn.fetch(
            {
                "workspace_id": "demo-payment",
                "access_scope_key": "payment-reader",
                "repository": repo,
                "ref": "develop",
            }
        )

    # Truncated tree rejected safely
    t_trunc, _ = _make_mock_github_transport(truncated_tree=True)
    with httpx.Client(transport=t_trunc) as client:
        conn_t = GitHubLiveConnector(
            approved_repository=repo,
            approved_branch="main",
            mode="live_synthetic",
            mapping_doc=mapping,
            client=client,
        )
        with pytest.raises(ConnectorError, match="truncated"):
            conn_t.fetch(
                {
                    "workspace_id": "demo-payment",
                    "access_scope_key": "payment-reader",
                    "repository": repo,
                    "ref": "main",
                }
            )

    # Compare incremental sync handles rename & removal tombstones
    t_cmp, _ = _make_mock_github_transport(compare_mode=True)
    with httpx.Client(transport=t_cmp) as client:
        conn_c = GitHubLiveConnector(
            approved_repository=repo,
            approved_branch="main",
            mode="live_synthetic",
            mapping_doc=mapping,
            client=client,
        )
        cmp_res = conn_c.fetch(
            {
                "workspace_id": "demo-payment",
                "access_scope_key": "payment-reader",
                "repository": repo,
                "ref": "main",
                "since_commit": "prevsha0000",
            }
        )
    assert cmp_res.authoritative_snapshot is False
    deleted_ids = {r.external_id for r in cmp_res.records if r.is_deleted}
    assert f"{repo}:docs/release-checklist.md" in deleted_ids
    assert f"{repo}:docs/analytics-export.md" in deleted_ids


@pytest.mark.integration
def test_live_github_cross_source_rag_quarantine_and_failure_safety() -> None:
    """Verify live GitHub read-only check, failed-scan safety, cross-source RAG, and quarantine."""
    settings = get_settings()
    if not (settings.github_repository and settings.github_read_token):
        pytest.skip("GitHub read credentials not configured in .env")

    # 1. Real read-only GitHub check + idempotent seed dry-run
    conn, scope = build_live_github_synthetic_scope(settings, "demo-payment")
    live_res = conn.fetch(scope)
    assert len(live_res.records) == 7
    assert all(r.is_synthetic for r in live_res.records)
    assert all(
        r.origin_url and r.origin_url.startswith(f"https://github.com/{settings.github_repository}/blob/")
        for r in live_res.records
    )

    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    import seed_github_synthetic

    dry = seed_github_synthetic.seed_github_docs(apply=False)
    assert all(item["action"] == "skip_existing" for item in dry["files"])

    # 2. Sync live_synthetic GitHub + chunk + index, then test failed-scan safety & RLS
    app = create_app(settings)
    SL = sessionmaker(bind=app.state.engine, autoflush=False, expire_on_commit=False)
    emb = BgeSmallOnnxProvider(model_id=settings.dense_model)
    budgeter = get_profile_c_budgeter(settings.dense_model, settings.reranker_model)
    run_connector_ingestion(
        SL,
        workspace_id="demo-payment",
        scope_keys=("payment-reader",),
        connector=conn,
        scope=scope,
    )
    chunk_workspace_records(
        SL, workspace_id="demo-payment", scope_keys=("payment-reader",), budgeter=budgeter
    )
    index_workspace_chunks(
        SL, workspace_id="demo-payment", scope_keys=("payment-reader",), provider=emb
    )

    t_fail, _ = _make_mock_github_transport(fail_status=401)
    with httpx.Client(transport=t_fail) as client:
        fail_conn = GitHubLiveConnector(
            approved_repository=settings.github_repository,
            approved_branch="main",
            mode="live_synthetic",
            client=client,
        )
        with pytest.raises(ConnectorError):
            run_connector_ingestion(
                SL,
                workspace_id="demo-payment",
                scope_keys=("payment-reader",),
                connector=fail_conn,
                scope=scope,
            )

    with SL() as db:
        principal = db.execute(
            select(Principal).where(Principal.username == "demo-analyst")
        ).scalar_one()
        pid = principal.id

    with SL() as db:
        with db.begin():
            set_rls_context(db, "demo-payment", ("payment-reader",))
            active_gh = (
                db.execute(
                    select(SourceRecord).where(
                        SourceRecord.workspace_id == "demo-payment",
                        SourceRecord.source_type == "github",
                        SourceRecord.is_deleted.is_(False),
                    )
                )
                .scalars()
                .all()
            )
            assert len(active_gh) == 7

        with db.begin():
            set_rls_context(db, "demo-restricted", ("restricted-reader",))
            leaked = (
                db.execute(
                    select(SourceRecord).where(
                        SourceRecord.workspace_id == "demo-payment",
                        SourceRecord.source_type == "github",
                    )
                )
                .scalars()
                .all()
            )
            assert leaked == []

    # Cross-source RAG packet includes live GitHub + live Jira PAY-1 + synthetic Teams
    reranker = MiniLmOnnxReranker(
        model_id=settings.reranker_model, max_length=settings.reranker_max_length
    )

    class _CountingStub:
        provider_name = "gemini"
        model_name = "gemini-3.5-flash-lite"
        calls = 0

        def generate_structured(
            self, *, system_prompt: str, user_prompt: str, timeout_seconds: float = 30.0
        ):
            self.calls += 1
            return GenerationOutput(
                raw_text=json.dumps(
                    {
                        "status": "answered",
                        "claims": [
                            {
                                "kind": "fact",
                                "text": "Release requires sandbox.",
                                "evidence_ids": ["E1"],
                            }
                        ],
                        "limitations": [],
                        "proposed_actions": [],
                    }
                ),
                provider=self.provider_name,
                model=self.model_name,
            )

    stub = _CountingStub()
    resp, pkt = execute_rag_query(
        SL,
        settings=settings,
        principal_id=pid,
        workspace_id="demo-payment",
        scope_keys=("payment-reader",),
        question="Why is PAY-104's Friday release at risk even though Jira says In Progress?",
        embedding_provider=emb,
        reranker=reranker,
        llm_provider=stub,
    )
    assert resp.status == "answered"
    sources = {i.source_type for i in pkt.items}
    assert {"github", "jira", "teams"}.issubset(sources)
    gh_urls = [i.origin_url for i in pkt.items if i.source_type == "github"]
    prefix = f"https://github.com/{settings.github_repository}/blob/"
    assert all(u and u.startswith(prefix) for u in gh_urls)

    # Stale packet invalidation when GitHub revision changes
    with SL() as db:
        with db.begin():
            set_rls_context(db, "demo-payment", ("payment-reader",))
            gh_item = next(i for i in pkt.items if i.source_type == "github")
            rec = db.get(SourceRecord, gh_item.record_id)
            assert rec is not None
            orig_rev = rec.current_revision_id
            rec.current_revision_id = uuid.uuid4()
            db.flush()
            still_ok, _ = recheck_packet_freshness_and_auth(
                db, principal_id=pid, workspace_id="demo-payment", packet=pkt
            )
            assert still_ok is False
            rec.current_revision_id = orig_rev
            db.flush()

            # Quarantined modified GitHub file blocked from Gemini (0 calls)
            t_mod, _ = _make_mock_github_transport(modified_content=True)
            with httpx.Client(transport=t_mod) as client:
                mod_conn = GitHubLiveConnector(
                    approved_repository=settings.github_repository,
                    approved_branch="main",
                    mode="live_synthetic",
                    client=client,
                )
                mod_res = mod_conn.fetch(scope)
                assert mod_res.records[0].is_synthetic is False

            bad_pkt = EvidencePacket(
                workspace_id="demo-payment",
                items=(
                    EvidencePacketItem(
                        evidence_id="E1",
                        source_type="github",
                        record_id=rec.id,
                        revision_id=orig_rev,
                        chunk_id=None,
                        project_key="PAY",
                        issue_keys=("PAY-1",),
                        title="Modified doc",
                        excerpt="Unapproved edit",
                        timestamp=None,
                        source_locator={"file_path": "docs/release-checklist.md"},
                        origin_url=gh_item.origin_url,
                        verification_state="quarantined_modified_content",
                    ),
                ),
            )
            # Flip raw_payload is_synthetic temporarily to verify guard
            from app.storage.models import SourceRevision

            rev = db.get(SourceRevision, orig_rev)
            assert rev is not None
            orig_payload = dict(rev.raw_payload)
            rev.raw_payload = {**orig_payload, "is_synthetic": False}
            db.flush()
            try:
                with pytest.raises(ProvenanceGuardError, match="Non-synthetic"):
                    validate_synthetic_provenance_for_gemini(
                        db,
                        settings=settings,
                        workspace_id="demo-payment",
                        question="What are the qa acceptance conditions in the release policy?",
                        packet=bad_pkt,
                    )
            finally:
                rev.raw_payload = orig_payload
