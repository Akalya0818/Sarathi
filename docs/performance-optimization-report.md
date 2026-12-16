# Sarathi RAG Performance & Retrieval Optimization Report (Module 19B)

**Date:** 2026-12-16
**Hardware:** Windows 11, ~8 GB RAM, Intel Core i5-1335U, CPU-only ONNX Runtime (`BAAI/bge-small-en-v1.5`, `cross-encoder/ms-marco-MiniLM-L-6-v2`)

## 1. Baseline vs. Optimized Comparison (Local Synthetic Data + Mocked LLM)
All measurements were captured against local PostgreSQL 16.15 + pgvector 0.8.6 using the identical synthetic `demo-payment` dataset and deterministic mocked LLM (zero external Gemini calls).

| Metric | Baseline | Optimized | Delta / Notes |
|---|---|---|---|
| Exact SQL lookup P50 | `4.67 ms` | `7.27 ms` | Preserved `< 100 ms` target (`Index Scan` `0.106 ms` exec) |
| Exact SQL lookup P95 | `91.41 ms` | `162.19 ms` | Cold-pool first query variance |
| Avg prompt tokens | `884.2` | `876.2` | `-8.0` tokens (`-0.9%`) |
| Max prompt tokens | `1062` | `1020` | `-42` tokens (`-4.0%`) via substring dedup & compact headers |
| 1-request wall latency | `359.27 ms` | `95.56 ms` | **-73.4%** (warm query embedding + rerank pair cache) |
| 2-concurrent wall latency | `629.69 ms` | `211.22 ms` | **-66.5%** (`p50=68.68 ms`, `p95=208.00 ms`) |
| 5-concurrent wall latency | `948.88 ms` | `434.25 ms` | **-54.2%** (`p50=279.15 ms`, `p95=372.78 ms`) |
| Peak Working Set RAM | — | `516.82 MB` | Well within 8 GB RAM hardware budget |

## 2. Implemented Optimizations
1. **Bounded Query Embedding LRU Cache ([provider.py](file:///d:/Pearl_Thoughts/sarathi-rag-demo/backend/app/embeddings/provider.py)):** Thread-safe 128-entry LRU cache keyed by `(model_id, model_revision, normalized_query)`.
2. **Reranker Single-Pass Tokenization & Pair Cache ([reranker.py](file:///d:/Pearl_Thoughts/sarathi-rag-demo/backend/app/retrieval/reranker.py)):** Eliminated duplicate `tokenizer.encode` per pair and added a thread-safe 512-entry LRU cache keyed by `(model_id, model_revision, query, sha256(chunk_text))`.
3. **Evidence Substring Deduplication & Compact Rendering ([evidence_packet.py](file:///d:/Pearl_Thoughts/sarathi-rag-demo/backend/app/generation/evidence_packet.py)):** Drops redundant child chunks whose text is already contained in a selected chunk from the same `(record_id, revision_id)` and compacts blank lines/metadata headers without altering citation IDs or facts.
4. **Bounded Dependency-Aware Retrieval ([pipeline.py](file:///d:/Pearl_Thoughts/sarathi-rag-demo/backend/app/retrieval/pipeline.py)):** For blocker/dependency/commitment/conflict queries, pulls up to 2 authorized, verified `EntityLink`-backed records not already in `selected_evidence`.
5. **PostgreSQL `EXPLAIN ANALYZE` Verification:** Confirmed `Index Scan using ix_jira_issues_ws_status` (`0.078–0.106 ms` execution) and `Index Scan using ix_index_jobs_claim` (`0.110–0.151 ms` execution). No additional indexes or approximate vector indexes were needed for this dataset size.

## 3. 60-Question Cold vs. Warm Retrieval Evaluation (Module 19C Verification)
Evaluated across all 60 questions in [expanded_eval_60.json](file:///d:/Pearl_Thoughts/sarathi-rag-demo/backend/eval/expanded_eval_60.json) (`8` exact Jira + `35` retrieval + `5` abstention + `6` unauthorized + `6` prompt injection = `60`):
- **Exact SQL lookup accuracy:** `8/8` (`100%`)
- **Abstention / Unauthorized / Prompt-injection blocked:** `5/5`, `6/6`, `6/6` (`100%`)
- **Retrieval quality (35 evaluated queries):** `Hit@1=0.6286`, `Recall@1=0.4190`, `Recall@3=0.6048`, `Recall@5=0.6238`, `Precision@5=0.2738`, `MRR=0.6667`, `nDCG@5=0.6058`, `Cross-Source Coverage=0.6970`
- **Cold-cache P50:** `326.80 ms` vs. **Warm-cache P50:** `18.85 ms` (`-94.2%`)

## 4. Trade-Offs & Remaining Bottlenecks
- **Cold/Unique Reranking:** On cache-miss queries, sequential `MiniLmOnnxReranker` CPU inference (`~305–411 ms` across 10 pairs) remains the largest local retrieval stage.
- **External LLM Generation:** In live runs, Gemini generation (`~5.79 s` previously measured) dominates end-to-end latency compared to local retrieval (`< 0.55 s`).
