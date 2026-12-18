import { useState } from "react";
import {
  CheckCircle2,
  ExternalLink,
  SearchCode,
} from "lucide-react";
import type { DiagnosticCandidate, QueryResponseOut } from "../api/client";
import { SourceBadge } from "../components/SourceBadge";

interface RetrievalInspectorScreenProps {
  question: string | null;
  lastResult: QueryResponseOut | null;
  onOpenEvidence: (recordId: string) => void;
  onGoToAsk: () => void;
}

interface UnifiedRow {
  chunk_id: string;
  record_id: string;
  source_type: string;
  dense_rank: number | null;
  dense_score: number | null;
  lexical_rank: number | null;
  lexical_score: number | null;
  rrf_rank: number | null;
  rrf_score: number | null;
  reranked_rank: number | null;
  rerank_score: number | null;
  selected: boolean;
  raw_text?: string;
  parent_text?: string | null;
}

export function RetrievalInspectorScreen({
  question,
  lastResult,
  onOpenEvidence,
  onGoToAsk,
}: RetrievalInspectorScreenProps) {
  const [expandedChunkId, setExpandedChunkId] = useState<string | null>(null);
  const diag = lastResult?.diagnostics;

  if (!lastResult || !diag) {
    return (
      <div className="space-y-5">
        <div className="rounded-2xl border border-slate-800/90 bg-slate-900/75 px-6 py-5">
          <h1 className="font-display text-2xl font-bold tracking-tight text-white">
            Ranking Trace
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Inspect vector similarity ranks, PostgreSQL full-text scores, RRF fusion, and cross-encoder reordering.
          </p>
        </div>
        <div className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/75 p-8">
          <div className="flex items-center gap-2.5 text-sm font-semibold text-white">
            <SearchCode className="h-5 w-5 text-cyan-400" />
            No query trace captured yet
          </div>
          <p className="max-w-xl text-xs leading-relaxed text-slate-400">
            Execute a query in Signal Copilot to visualize dense vector candidates,
            PostgreSQL full-text search (ts_rank_cd) hits, Reciprocal Rank Fusion,
            and cross-encoder reranking scores.
          </p>
          <button
            type="button"
            onClick={onGoToAsk}
            className="rounded-xl bg-gradient-to-r from-cyan-500 to-indigo-500 px-4 py-2 text-xs font-bold text-slate-950 shadow-[0_0_20px_rgba(6,182,212,0.2)] transition hover:brightness-110"
          >
            Launch Signal Copilot
          </button>
        </div>
      </div>
    );
  }

  const rowMap = new Map<string, UnifiedRow>();
  const ensureRow = (c: DiagnosticCandidate): UnifiedRow => {
    const existing = rowMap.get(c.chunk_id);
    if (existing) return existing;
    const created: UnifiedRow = {
      chunk_id: c.chunk_id,
      record_id: c.record_id,
      source_type: c.source_type,
      dense_rank: null,
      dense_score: null,
      lexical_rank: null,
      lexical_score: null,
      rrf_rank: null,
      rrf_score: null,
      reranked_rank: null,
      rerank_score: null,
      selected: false,
      raw_text: c.raw_text,
      parent_text: c.parent_text,
    };
    rowMap.set(c.chunk_id, created);
    return created;
  };

  (diag.dense_candidates ?? []).forEach((c, idx) => {
    const r = ensureRow(c);
    r.dense_rank = c.dense_rank ?? idx + 1;
    r.dense_score = c.dense_score ?? null;
  });

  (diag.lexical_candidates ?? []).forEach((c, idx) => {
    const r = ensureRow(c);
    r.lexical_rank = c.lexical_rank ?? idx + 1;
    r.lexical_score = c.lexical_score ?? null;
  });

  (diag.rrf_candidates ?? []).forEach((c, idx) => {
    const r = ensureRow(c);
    r.rrf_rank = c.rrf_rank ?? idx + 1;
    r.rrf_score = c.rrf_score ?? null;
  });

  (diag.reranked_candidates ?? []).forEach((c, idx) => {
    const r = ensureRow(c);
    r.reranked_rank = c.final_rank ?? idx + 1;
    r.rerank_score = c.rerank_score ?? null;
  });

  (diag.selected_evidence ?? []).forEach((c) => {
    const r = ensureRow(c);
    r.selected = true;
    r.raw_text = c.raw_text ?? r.raw_text;
    r.parent_text = c.parent_text ?? r.parent_text;
    if (c.final_rank !== undefined) r.reranked_rank = c.final_rank;
    if (c.rerank_score !== undefined) r.rerank_score = c.rerank_score;
  });

  const rows = Array.from(rowMap.values()).sort((a, b) => {
    if (a.selected !== b.selected) return a.selected ? -1 : 1;
    const ra = a.reranked_rank ?? a.rrf_rank ?? 999;
    const rb = b.reranked_rank ?? b.rrf_rank ?? 999;
    return ra - rb;
  });

  const timings = diag.timings_ms ?? lastResult.timings_ms ?? {};

  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-slate-800/90 bg-slate-900/75 px-6 py-5">
        <h1 className="font-display text-2xl font-bold tracking-tight text-white">
          Ranking Trace
        </h1>
        <p className="mt-1 text-sm text-slate-400">
          Inspect vector similarity ranks, PostgreSQL full-text scores (ts_rank_cd),
          RRF fusion, and cross-encoder reordering.
        </p>
      </div>

      <div className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/75 p-6">
        <div className="text-[11px] font-semibold tracking-wider text-cyan-300 uppercase">
          Evaluated Prompt
        </div>
        <p className="text-base font-semibold text-white">
          {question ?? "Latest authorized prompt"}
        </p>

        <div className="grid gap-3 border-t border-slate-800 pt-4 text-xs sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
            <span className="text-slate-400">Execution Path</span>
            <p className="mt-1 font-mono font-semibold text-cyan-300">
              {diag.route ?? lastResult.route ?? "hybrid"}
            </p>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
            <span className="text-slate-400">Cross-Encoder</span>
            <p className="mt-1 font-semibold text-white">
              {diag.reranking_used ? "Applied" : "Bypassed"}
              {diag.fallback_reason && (
                <span className="ml-1 text-amber-300">({diag.fallback_reason})</span>
              )}
            </p>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
            <span className="text-slate-400">Funnel Volume</span>
            <p className="mt-1 font-mono text-slate-200">
              Vector {(diag.dense_candidates ?? []).length} · FTS{" "}
              {(diag.lexical_candidates ?? []).length} · RRF{" "}
              {(diag.rrf_candidates ?? []).length} · Kept{" "}
              {(diag.selected_evidence ?? []).length}
            </p>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
            <span className="text-slate-400">SQL Bypass</span>
            <p className="mt-1 font-semibold text-white">
              {diag.bypassed_retrieval ? "Direct SQL Query" : "No"}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap gap-2 border-t border-slate-800 pt-3 text-[11px]">
          {Object.entries(timings).map(([k, v]) => (
            <span
              key={k}
              className="rounded-lg border border-slate-700/80 bg-slate-950/80 px-2.5 py-1 font-mono text-cyan-200"
            >
              {k}: {typeof v === "number" ? v.toFixed(2) : v} ms
            </span>
          ))}
        </div>
      </div>

      <div className="overflow-hidden rounded-2xl border border-slate-800 bg-slate-900/75">
        <div className="border-b border-slate-800 px-6 py-4">
          <h2 className="font-display text-base font-semibold text-white">
            Candidate Funnel &amp; Score Progression
          </h2>
          <p className="mt-0.5 text-xs text-slate-400">
            Raw cosine similarity, PostgreSQL FTS ts_rank_cd, RRF scores, and
            cross-encoder logits displayed without synthetic percentages.
          </p>
        </div>

        {rows.length === 0 ? (
          <p className="p-6 text-xs text-slate-400">
            No vector or lexical candidates recorded (direct SQL path bypassed retrieval).
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-950/80 text-slate-400">
                <tr className="border-b border-slate-800">
                  <th className="px-4 py-3 font-medium">Segment</th>
                  <th className="px-4 py-3 font-medium">Feed</th>
                  <th className="px-4 py-3 font-medium">Dense (Cosine)</th>
                  <th className="px-4 py-3 font-medium">Lexical (PG FTS)</th>
                  <th className="px-4 py-3 font-medium">RRF Rank</th>
                  <th className="px-4 py-3 font-medium">Rerank Position</th>
                  <th className="px-4 py-3 font-medium">Promoted</th>
                  <th className="px-4 py-3 font-medium">View</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {rows.map((r) => (
                  <tr
                    key={r.chunk_id}
                    className={
                      r.selected
                        ? "bg-cyan-500/[0.07] hover:bg-cyan-500/[0.11]"
                        : "hover:bg-slate-800/40"
                    }
                  >
                    <td className="px-4 py-3 font-mono text-slate-200">
                      {r.chunk_id.slice(0, 8)}
                    </td>
                    <td className="px-4 py-3">
                      <SourceBadge sourceType={r.source_type} />
                    </td>
                    <td className="px-4 py-3 font-mono text-slate-300">
                      {r.dense_rank !== null
                        ? `#${r.dense_rank} (${r.dense_score?.toFixed(3) ?? "—"})`
                        : "—"}
                    </td>
                    <td className="px-4 py-3 font-mono text-slate-300">
                      {r.lexical_rank !== null
                        ? `#${r.lexical_rank} (${r.lexical_score?.toFixed(3) ?? "—"})`
                        : "—"}
                    </td>
                    <td className="px-4 py-3 font-mono text-slate-300">
                      {r.rrf_rank !== null
                        ? `#${r.rrf_rank} (${r.rrf_score?.toFixed(4) ?? "—"})`
                        : "—"}
                    </td>
                    <td className="px-4 py-3 font-mono text-indigo-300">
                      {r.reranked_rank !== null
                        ? `#${r.reranked_rank} (${r.rerank_score?.toFixed(3) ?? "—"})`
                        : "—"}
                    </td>
                    <td className="px-4 py-3">
                      {r.selected ? (
                        <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 font-medium text-emerald-300">
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          Yes
                        </span>
                      ) : (
                        <span className="text-slate-500">No</span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-3">
                        {(r.raw_text || r.parent_text) && (
                          <button
                            type="button"
                            onClick={() =>
                              setExpandedChunkId((prev) =>
                                prev === r.chunk_id ? null : r.chunk_id
                              )
                            }
                            className="font-medium text-cyan-300 hover:underline"
                          >
                            {expandedChunkId === r.chunk_id ? "Hide" : "Payload"}
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => onOpenEvidence(r.record_id)}
                          className="inline-flex items-center gap-1 text-slate-300 hover:text-cyan-300 hover:underline"
                        >
                          <ExternalLink className="h-3 w-3" />
                          Artifact
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {expandedChunkId && (
        <div className="space-y-4 rounded-2xl border border-cyan-500/30 bg-slate-900/90 p-6">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-semibold tracking-wider text-cyan-300 uppercase">
              Segment &amp; Parent Payload ({expandedChunkId.slice(0, 8)})
            </h3>
            <button
              type="button"
              onClick={() => setExpandedChunkId(null)}
              className="rounded-lg border border-slate-700 px-2.5 py-1 text-xs text-slate-300 hover:bg-slate-800 hover:text-white"
            >
              Dismiss
            </button>
          </div>
          {(() => {
            const target = rowMap.get(expandedChunkId);
            if (!target) return null;
            return (
              <div className="grid gap-4 lg:grid-cols-2">
                <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-4">
                  <p className="mb-2 text-[11px] font-semibold tracking-wider text-slate-400 uppercase">
                    Child Segment
                  </p>
                  <pre className="whitespace-pre-wrap break-words font-mono text-xs leading-relaxed text-slate-200">
                    {target.raw_text ?? "—"}
                  </pre>
                </div>
                <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-4">
                  <p className="mb-2 text-[11px] font-semibold tracking-wider text-indigo-300 uppercase">
                    Enclosing Parent Context
                  </p>
                  <pre className="whitespace-pre-wrap break-words font-mono text-xs leading-relaxed text-slate-300">
                    {target.parent_text ?? "No parent container attached"}
                  </pre>
                </div>
              </div>
            );
          })()}
        </div>
      )}
    </div>
  );
}
