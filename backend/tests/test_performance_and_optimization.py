"""Module 19B tests: caching, token deduplication, exact SQL latency, and dependency retrieval."""

from __future__ import annotations

import time
import uuid

from fastapi.testclient import TestClient

from app.config import get_settings
from app.embeddings.provider import BgeSmallOnnxProvider
from app.generation.evidence_packet import build_evidence_packet
from app.main import create_app
from app.retrieval.pipeline import (
    RerankedEvidence,
    RetrievalDiagnostics,
    RetrievalResult,
    run_authorized_retrieval,
)
from app.retrieval.reranker import MiniLmOnnxReranker
from app.storage.rls import set_rls_context


def test_embedding_and_reranker_bounded_caches():
    settings = get_settings()
    emb = BgeSmallOnnxProvider(model_id=settings.dense_model)
    reranker = MiniLmOnnxReranker(model_id=settings.reranker_model)

    v1 = emb.embed_query("Why is PAY-104 blocked?")
    v2 = emb.embed_query("  Why is PAY-104 blocked? ")
    assert v1 == v2
    assert len(emb._query_cache) >= 1

    s1 = reranker.score_pair("Why is PAY-104 blocked?", "Sandbox credentials are missing.")
    s2 = reranker.score_pair("Why is PAY-104 blocked?", "Sandbox credentials are missing.")
    assert s1 == s2
    assert len(reranker._pair_cache) >= 1


def test_evidence_packet_substring_dedup_and_exact_sql_speed():
    rec_id = uuid.uuid4()
    ev_full = RerankedEvidence(
        chunk_id=uuid.uuid4(),
        record_id=rec_id,
        parent_chunk_id=None,
        source_type="github",
        chunk_type="section",
        raw_text="PAY-104 requires QA sign-off and sandbox credentials before release.",
        embedding_text="PAY-104 requires QA sign-off",
        source_locator={"path": "docs/payment-release.md"},
        entity_keys=("PAY-104",),
        dense_rank=1,
        dense_score=0.9,
        lexical_rank=1,
        lexical_score=0.8,
        rrf_rank=1,
        rrf_score=0.03,
        rerank_score=5.0,
        final_rank=1,
        parent_text=None,
    )
    ev_sub = RerankedEvidence(
        chunk_id=uuid.uuid4(),
        record_id=rec_id,
        parent_chunk_id=None,
        source_type="github",
        chunk_type="child",
        raw_text="PAY-104 requires QA sign-off",
        embedding_text="PAY-104 requires QA sign-off",
        source_locator={"path": "docs/payment-release.md"},
        entity_keys=("PAY-104",),
        dense_rank=2,
        dense_score=0.85,
        lexical_rank=None,
        lexical_score=None,
        rrf_rank=2,
        rrf_score=0.015,
        rerank_score=4.5,
        final_rank=2,
        parent_text=None,
    )
    res = RetrievalResult(
        route="semantic",
        exact_lookups=(),
        selected_evidence=(ev_full, ev_sub),
        diagnostics=RetrievalDiagnostics(
            route="semantic",
            bypassed_retrieval=False,
            reranking_used=True,
            fallback_reason=None,
        ),
    )
    pkt = build_evidence_packet(workspace_id="demo-payment", retrieval=res)
    assert len(pkt.items) == 1
    assert "[E1]" in pkt.render_prompt_block()

    settings = get_settings()
    app = create_app(settings)
    with TestClient(app):
        SessionLocal = app.state.session_factory
        emb = BgeSmallOnnxProvider(model_id=settings.dense_model)
        reranker = MiniLmOnnxReranker(model_id=settings.reranker_model)
        # Warm exact SQL lookup must bypass retrieval and stay fast
        for _ in range(2):
            t0 = time.perf_counter()
            with SessionLocal() as db:
                with db.begin():
                    set_rls_context(db, "demo-payment", ("payment-reader", "default"))
                    out = run_authorized_retrieval(
                        db,
                        workspace_id="demo-payment",
                        scope_keys=("payment-reader", "default"),
                        question="What is the current status of PAY-104?",
                        embedding_provider=emb,
                        reranker=reranker,
                    )
            elapsed_ms = (time.perf_counter() - t0) * 1000
        assert out.diagnostics.bypassed_retrieval is True
        assert elapsed_ms < 100.0
