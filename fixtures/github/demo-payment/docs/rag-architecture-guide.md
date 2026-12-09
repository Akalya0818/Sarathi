# Sarathi RAG Architecture & Retrieval-Augmented Generation Guide

- **Document ID:** `RAG-101`
- **Project:** `PAY` / Platform Knowledge Base
- **Scope:** How Retrieval-Augmented Generation (RAG) works in Sarathi

## What is Retrieval-Augmented Generation (RAG)?

Retrieval-Augmented Generation (RAG) is an AI architecture that grounds Large Language Model (LLM) answers in verified, up-to-date source documents rather than relying solely on static model weights. Instead of guessing from memory, the system first retrieves relevant authorized excerpts from a knowledge base and supplies them as bounded evidence to the LLM, requiring inline citations for every factual claim.

## How Sarathi's RAG Pipeline Works

1. **Three-Source Ingestion & Normalization:** Sarathi ingests GitHub Markdown files, Microsoft Teams conversations, and Jira issues into PostgreSQL with deterministic UUIDv5 IDs, SHA-256 content hashes, revision tracking, and soft-delete tombstones.
2. **Source-Aware Hierarchical Chunking:** Markdown is split along heading and code/table boundaries; Teams messages are grouped by reply threads and 30-minute time windows; Jira issues separate current ticket state from changelog events. Each child chunk is enriched with a contextual prefix (source, repo/channel, project, issue key) and linked to a parent container chunk.
3. **Local Embeddings & Full-Text Indexing:** Child chunks are embedded locally using `BAAI/bge-small-en-v1.5` (384-dimensional normalized vectors via ONNX Runtime) and stored in `pgvector`, alongside PostgreSQL `tsvector` GIN full-text indexes (`english` for prose and `simple` for exact identifiers like `PAY-104`).
4. **Hybrid Retrieval, RRF & Cross-Encoder Reranking:** Exact Jira status/assignee lookups bypass embeddings and the LLM via direct SQL. Semantic and cross-source queries run both pgvector cosine search (Top-20) and PostgreSQL full-text search `ts_rank_cd` (Top-20), merge candidates using Reciprocal Rank Fusion (RRF, `k=60`), rerank the Top-10 using `cross-encoder/ms-marco-MiniLM-L-6-v2` (ONNX), and expand parent context for the Top-5 evidence items.
5. **Entity Linking & Delivery Episodes:** Explicit issue keys (`PAY-104`) and project mappings link related GitHub, Teams, and Jira records into read-only Delivery Episodes that separate recorded facts from inferred risks and conflicts.
6. **Grounded Generation, Citation Validation & Security:** Answers are generated using `gemini-3.5-flash-lite` with strict JSON schema output (`fact`, `reported`, `inference`, `proposed_action`). Every material claim must cite a server-assigned evidence ID (`E1`, `E2`, ...), and PostgreSQL Row-Level Security (RLS) plus post-generation authorization rechecks ensure unauthorized or stale records are never returned.
