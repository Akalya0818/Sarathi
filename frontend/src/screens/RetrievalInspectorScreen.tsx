import { useState } from "react";
import {
  CheckCircle2,
  ExternalLink,
  SearchCode,
  Sparkles,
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

function ScoreBar({ value, max, color }: { value: number; max: number; color: string }) {
  const pct = Math.max(4, Math.min(100, Math.round((Math.max(0, value) / Math.max(0.0001, max)) * 100)));
  return (
    <div className="mt-1 h-1 w-20 overflow-hidden rounded-full bg-slate-800">
      <div className={`h-full rounded-full ${color}`} style={{ width: `${pct}%` }} />
    </div>
  );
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
        <div>
          <p className="font-mono text-[10px] font-semibold uppercase tracking-[0.2em] text-cyan-400">
            Signal Waterfall
          </p>
          <h1 className="font-display mt-1 text-3xl font-bold tracking-tight text-white">
            Retrieval Inspector
          </h1>
        </div>
        <div className="glass-panel rounded-3xl p-8 text-center space-y-4">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl border border-cyan-400/25 bg-cyan-500/10 text-cyan-300">
            <SearchCode className="h-6 w-6" />
          </div>
          <h2 className="font-display text-lg font-semibold text-white">
            No retrieval trace loaded yet
          </h2>
          <p className="mx-auto max-w-md text-xs leading-relaxed text-slate-400">
            Run a question in Ask Sarathi to inspect live dense vector candidates,
            PostgreSQL full-text search (ts_rank_cd), Reciprocal Rank Fusion, and
            cross-encoder reranking logits.
          </p>
          <button
            type="button"
            onClick={onGoToAsk}
            className="inline-flex items-center gap-2 rounded-full bg-gradient-to-r from-cyan-400 to-indigo-500 px-5 py-2.5 text-xs font-bold text-slate-950 shadow-[0_0_20px_-6px_rgba(34,211,238,0.65)]"
          >
            <Sparkles className="h-3.5 w-3.5" />
            Go to Ask Sarathi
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

  const maxDense = Math.max(0.01, ...rows.map((r) => r.dense_score ?? 0));
  const maxLex = Math.max(0.01, ...rows.map((r) => r.lexical_score ?? 0));
  const maxRrf = Math.max(0.001, ...rows.map((r) => r.rrf_score ?? 0));
  const timings = diag.timings_ms ?? lastResult.timings_ms ?? {};

  return (
    <div className="space-y-6">
      <div>
        <p className="font-mono text-[10px] font-semibold uppercase tracking-[0.2em] text-cyan-400">
          Signal Waterfall
        </p>
        <h1 className="font-display mt-1 text-3xl font-bold tracking-tight text-white">
          Retrieval Inspector
        </h1>
        <p className="mt-1 text-sm text-slate-400">
          Inspect dense cosine, PostgreSQL FTS (ts_rank_cd), Reciprocal Rank Fusion, and cross-encoder rerank scores.
        </p>
      </div>

      {/* Evaluated Question + Timing Telemetry */}
      <div className="glass-panel rounded-3xl p-5 space-y-4">
        <div>
          <span className="font-mono text-[10px] font-semibold uppercase tracking-[0.16em] text-slate-400">
            Evaluated Question
          </span>
          <p className="font-display mt-1 text-base font-semibold text-white">
            {question ?? "Latest authorized query"}
          </p>
        </div>

        <div className="grid gap-3 border-t border-slate-800/80 pt-4 text-xs sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 px-3.5 py-2.5">
            <div className="font-mono text-[10px] text-slate-500 uppercase">Route</div>
            <div className="mt-0.5 font-mono font-semibold text-cyan-300">
              {diag.route ?? lastResult.route ?? "hybrid"}
            </div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 px-3.5 py-2.5">
            <div className="font-mono text-[10px] text-slate-500 uppercase">Reranking</div>
            <div className="mt-0.5 font-semibold text-white">
              {diag.reranking_used ? "Executed" : "Skipped"}
              {diag.fallback_reason && (
                <span className="ml-1 font-normal text-amber-300">({diag.fallback_reason})</span>
              )}
            </div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 px-3.5 py-2.5">
            <div className="font-mono text-[10px] text-slate-500 uppercase">Candidates</div>
            <div className="mt-0.5 font-mono text-slate-200">
              D:{(diag.dense_candidates ?? []).length} · F:{(diag.lexical_candidates ?? []).length} · R:{(diag.rrf_candidates ?? []).length} · S:{(diag.selected_evidence ?? []).length}
            </div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 px-3.5 py-2.5">
            <div className="font-mono text-[10px] text-slate-500 uppercase">Bypassed</div>
            <div className="mt-0.5 font-semibold text-white">
              {diag.bypassed_retrieval ? "Yes (Exact SQL)" : "No"}
            </div>
          </div>
        </div>

        <div className="flex flex-wrap gap-2 border-t border-slate-800/80 pt-3">
          {Object.entries(timings).map(([k, v]) => (
            <span
              key={k}
              className="rounded-full border border-indigo-400/25 bg-indigo-500/10 px-3 py-1 font-mono text-[10px] text-indigo-200"
            >
              {k}: <span className="text-white">{typeof v === "number" ? v.toFixed(2) : v} ms</span>
            </span>
          ))}
        </div>
      </div>

      {/* Candidate Ranking Waterfall Table */}
      <div className="glass-panel overflow-hidden rounded-3xl">
        <div className="border-b border-slate-800/80 bg-slate-900/50 px-5 py-4">
          <h2 className="font-display text-sm font-semibold text-white">
            Candidate Signal Comparison
          </h2>
          <p className="mt-0.5 text-[11px] text-slate-400">
            Raw cosine similarity, PostgreSQL FTS ts_rank_cd, RRF, and cross-encoder logits — never confidence percentages.
          </p>
        </div>

        {rows.length === 0 ? (
          <p className="p-6 text-xs text-slate-400">
            No vector/FTS candidates (exact SQL lookup route bypassed retrieval).
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 bg-slate-950/70 font-mono text-[10px] uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="px-4 py-3 font-medium">Chunk</th>
                  <th className="px-4 py-3 font-medium">Source</th>
                  <th className="px-4 py-3 font-medium">Dense</th>
                  <th className="px-4 py-3 font-medium">Lexical (FTS)</th>
                  <th className="px-4 py-3 font-medium">RRF</th>
                  <th className="px-4 py-3 font-medium">Reranked</th>
                  <th className="px-4 py-3 font-medium">Selected</th>
                  <th className="px-4 py-3 font-medium">Inspect</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {rows.map((r) => (
                  <tr
                    key={r.chunk_id}
                    className={`transition-colors hover:bg-slate-900/60 ${
                      r.selected ? "bg-teal-500/[0.06]" : ""
                    }`}
                  >
                    <td className="px-4 py-3 font-mono text-slate-200">
                      {r.chunk_id.slice(0, 8)}
                    </td>
                    <td className="px-4 py-3">
                      <SourceBadge sourceType={r.source_type} />
                    </td>
                    <td className="px-4 py-3 font-mono text-slate-200">
                      {r.dense_rank !== null ? (
                        <>
                          <div>
                            #{r.dense_rank}{" "}
                            <span className="text-violet-300">
                              ({r.dense_score?.toFixed(3) ?? "—"})
                            </span>
                          </div>
                          <ScoreBar
                            value={r.dense_score ?? 0}
                            max={maxDense}
                            color="bg-violet-400"
                          />
                        </>
                      ) : (
                        <span className="text-slate-600">—</span>
                      )}
                    </td>
                    <td className="px-4 py-3 font-mono text-slate-200">
                      {r.lexical_rank !== null ? (
                        <>
                          <div>
                            #{r.lexical_rank}{" "}
                            <span className="text-amber-300">
                              ({r.lexical_score?.toFixed(3) ?? "—"})
                            </span>
                          </div>
                          <ScoreBar
                            value={r.lexical_score ?? 0}
                            max={maxLex}
                            color="bg-amber-400"
                          />
                        </>
                      ) : (
                        <span className="text-slate-600">—</span>
                      )}
                    </td>
                    <td className="px-4 py-3 font-mono text-slate-200">
                      {r.rrf_rank !== null ? (
                        <>
                          <div>
                            #{r.rrf_rank}{" "}
                            <span className="text-cyan-300">
                              ({r.rrf_score?.toFixed(4) ?? "—"})
                            </span>
                          </div>
                          <ScoreBar
                            value={r.rrf_score ?? 0}
                            max={maxRrf}
                            color="bg-cyan-400"
                          />
                        </>
                      ) : (
                        <span className="text-slate-600">—</span>
                      )}
                    </td>
                    <td className="px-4 py-3 font-mono text-slate-200">
                      {r.reranked_rank !== null ? (
                        <span>
                          #{r.reranked_rank}{" "}
                          <span className="text-teal-300">
                            ({r.rerank_score?.toFixed(3) ?? "—"})
                          </span>
                        </span>
                      ) : (
                        <span className="text-slate-600">—</span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      {r.selected ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-teal-500/15 px-2.5 py-0.5 text-[11px] font-medium text-teal-300">
                          <CheckCircle2 className="h-3 w-3" />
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
                            {expandedChunkId === r.chunk_id ? "Hide" : "Text"}
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => onOpenEvidence(r.record_id)}
                          className="inline-flex items-center gap-1 text-slate-400 hover:text-white hover:underline"
                        >
                          <ExternalLink className="h-3 w-3" />
                          Source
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

      {/* Expanded candidate text */}
      {expandedChunkId && (
        <div className="glass-panel rounded-3xl p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="font-mono text-[11px] font-semibold uppercase tracking-wider text-cyan-300">
              Candidate &amp; Parent Context ({expandedChunkId.slice(0, 8)})
            </h3>
            <button
              type="button"
              onClick={() => setExpandedChunkId(null)}
              className="rounded-full border border-slate-700 px-3 py-1 text-xs text-slate-300 hover:border-cyan-400/50"
            >
              Close
            </button>
          </div>
          {(() => {
            const target = rowMap.get(expandedChunkId);
            if (!target) return null;
            return (
              <div className="grid gap-3 lg:grid-cols-2">
                <div className="overflow-hidden rounded-2xl border border-slate-800 bg-[#060911]">
                  <div className="border-b border-slate-800/80 bg-slate-900/50 px-3.5 py-2 font-mono text-[10px] text-slate-400 uppercase">
                    Selected Child Chunk
                  </div>
                  <pre className="whitespace-pre-wrap break-words p-3.5 font-mono text-xs text-slate-200">
                    {target.raw_text ?? "—"}
                  </pre>
                </div>
                <div className="overflow-hidden rounded-2xl border border-indigo-400/20 bg-[#060a14]">
                  <div className="border-b border-indigo-400/15 bg-indigo-500/10 px-3.5 py-2 font-mono text-[10px] text-indigo-300 uppercase">
                    Parent Context
                  </div>
                  <pre className="whitespace-pre-wrap break-words p-3.5 font-mono text-xs text-slate-300">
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
