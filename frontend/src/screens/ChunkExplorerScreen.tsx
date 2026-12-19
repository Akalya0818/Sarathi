import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  Loader2,
} from "lucide-react";
import {
  ApiError,
  fetchChunks,
  type ChunkOut,
  type OverviewOut,
  type SourceType,
} from "../api/client";
import { SourceBadge } from "../components/SourceBadge";

interface ChunkExplorerScreenProps {
  token: string;
  workspaceId: string;
  overview: OverviewOut | null;
  onOpenEvidence: (recordId: string) => void;
  onAuthExpired: () => void;
}

const PAGE_SIZE = 10;

export function ChunkExplorerScreen({
  token,
  workspaceId,
  overview,
  onOpenEvidence,
  onAuthExpired,
}: ChunkExplorerScreenProps) {
  const [sourceFilter, setSourceFilter] = useState<SourceType | "">("");
  const [chunkTypeFilter, setChunkTypeFilter] = useState("");
  const [issueKey, setIssueKey] = useState("");
  const [projectKey, setProjectKey] = useState("");
  const [includeParents, setIncludeParents] = useState(false);
  const [offset, setOffset] = useState(0);
  const [chunks, setChunks] = useState<ChunkOut[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [viewMode, setViewMode] = useState<"compare" | "raw" | "enriched">(
    "compare"
  );

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchChunks(token, {
        workspaceId,
        sourceType: sourceFilter,
        chunkType: chunkTypeFilter || undefined,
        issueKey,
        projectKey,
        includeParents,
        limit: PAGE_SIZE,
        offset,
      });
      setChunks(res.items);
      setTotal(res.total);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onAuthExpired();
      }
      setError(err instanceof Error ? err.message : "Failed to load chunks");
    } finally {
      setLoading(false);
    }
  }, [
    token,
    workspaceId,
    sourceFilter,
    chunkTypeFilter,
    issueKey,
    projectKey,
    includeParents,
    offset,
    onAuthExpired,
  ]);

  useEffect(() => {
    void load();
  }, [load]);

  const embeddingMeta = overview
    ? `${overview.runtime_config.dense_model} (${overview.runtime_config.dense_dimension}d)`
    : "BAAI/bge-small-en-v1.5 (384d)";

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="font-mono text-[10px] font-semibold uppercase tracking-[0.2em] text-violet-400">
            Hierarchical Diff View
          </p>
          <h1 className="font-display mt-1 text-3xl font-bold tracking-tight text-white">
            Chunk Explorer
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Compare original text against contextually enriched embedding inputs and token budgets.
          </p>
        </div>

        <div className="inline-flex rounded-full border border-slate-800 bg-slate-900/90 p-1 text-xs">
          {(
            [
              { id: "compare", label: "Side-by-side" },
              { id: "raw", label: "Original" },
              { id: "enriched", label: "Enriched" },
            ] as const
          ).map((m) => (
            <button
              key={m.id}
              type="button"
              onClick={() => setViewMode(m.id)}
              className={`rounded-full px-3.5 py-1.5 font-medium transition-all ${
                viewMode === m.id
                  ? "bg-cyan-400/20 text-cyan-200 ring-1 ring-cyan-400/40"
                  : "text-slate-400 hover:text-slate-100"
              }`}
            >
              {m.label}
            </button>
          ))}
        </div>
      </div>

      {/* Frosted Filter Dock */}
      <div className="glass-panel grid gap-3 rounded-2xl p-4 sm:grid-cols-2 lg:grid-cols-5">
        <div>
          <label
            htmlFor="chunk-source-filter"
            className="block font-mono text-[10px] font-semibold uppercase tracking-wider text-slate-400"
          >
            Source
          </label>
          <select
            id="chunk-source-filter"
            value={sourceFilter}
            onChange={(e) => {
              setOffset(0);
              setSourceFilter(e.target.value as SourceType | "");
            }}
            className="mt-1.5 w-full rounded-xl border border-slate-700/80 bg-[#060911] px-3 py-2 text-xs text-slate-100 focus:border-cyan-400 focus:outline-none"
          >
            <option value="">All sources</option>
            <option value="github">GitHub</option>
            <option value="teams">Teams</option>
            <option value="jira">Jira</option>
          </select>
        </div>

        <div>
          <label
            htmlFor="chunk-subtype-filter"
            className="block font-mono text-[10px] font-semibold uppercase tracking-wider text-slate-400"
          >
            Subtype
          </label>
          <select
            id="chunk-subtype-filter"
            value={chunkTypeFilter}
            onChange={(e) => {
              setOffset(0);
              setChunkTypeFilter(e.target.value);
            }}
            className="mt-1.5 w-full rounded-xl border border-slate-700/80 bg-[#060911] px-3 py-2 text-xs text-slate-100 focus:border-cyan-400 focus:outline-none"
          >
            <option value="">All subtypes</option>
            <option value="github_commit">GitHub Commit</option>
            <option value="github_pr">GitHub PR</option>
            <option value="github_workflow">GitHub Workflow</option>
            <option value="github_deployment">GitHub Deployment</option>
            <option value="comment">Jira Comment</option>
            <option value="attachment_page">Jira Attachment Page</option>
          </select>
        </div>

        <div>
          <label
            htmlFor="chunk-issue-filter"
            className="block font-mono text-[10px] font-semibold uppercase tracking-wider text-slate-400"
          >
            Issue key
          </label>
          <input
            id="chunk-issue-filter"
            type="text"
            value={issueKey}
            onChange={(e) => {
              setOffset(0);
              setIssueKey(e.target.value);
            }}
            placeholder="e.g. PAY-104"
            className="mt-1.5 w-full rounded-xl border border-slate-700/80 bg-[#060911] px-3 py-2 font-mono text-xs text-slate-100 placeholder:text-slate-600 focus:border-cyan-400 focus:outline-none"
          />
        </div>

        <div>
          <label
            htmlFor="chunk-project-filter"
            className="block font-mono text-[10px] font-semibold uppercase tracking-wider text-slate-400"
          >
            Project key
          </label>
          <input
            id="chunk-project-filter"
            type="text"
            value={projectKey}
            onChange={(e) => {
              setOffset(0);
              setProjectKey(e.target.value);
            }}
            placeholder="e.g. PAY"
            className="mt-1.5 w-full rounded-xl border border-slate-700/80 bg-[#060911] px-3 py-2 font-mono text-xs text-slate-100 placeholder:text-slate-600 focus:border-cyan-400 focus:outline-none"
          />
        </div>

        <div className="flex items-end pb-1.5">
          <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-slate-300">
            <input
              type="checkbox"
              checked={includeParents}
              onChange={(e) => {
                setOffset(0);
                setIncludeParents(e.target.checked);
              }}
              className="rounded border-slate-600 bg-slate-900 text-cyan-400 focus:ring-cyan-400"
            />
            Include parents
          </label>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-2xl border border-rose-500/35 bg-rose-500/12 p-4 text-sm text-rose-200"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <div className="glass-panel flex items-center gap-2.5 rounded-2xl p-6 text-sm text-slate-300">
          <Loader2 className="h-4 w-4 animate-spin text-cyan-400" />
          <span>Loading authorized chunks...</span>
        </div>
      ) : chunks.length === 0 ? (
        <div className="glass-panel rounded-2xl p-6 text-sm text-slate-400">
          No chunks match the current filters in this workspace.
        </div>
      ) : (
        <div className="space-y-4">
          {chunks.map((chunk) => {
            const pct = Math.min(100, Math.round((chunk.token_count / 440) * 100));
            return (
              <article
                key={chunk.chunk_id}
                className="glass-panel overflow-hidden rounded-3xl"
              >
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800/80 bg-slate-900/50 px-5 py-3.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <SourceBadge sourceType={chunk.source_type} />
                    <span className="rounded-md border border-slate-700/80 bg-slate-950/70 px-2 py-0.5 font-mono text-[10px] text-slate-300">
                      {chunk.chunk_type} · {chunk.chunking_version}
                    </span>
                    <span
                      className={`rounded-full px-2.5 py-0.5 font-mono text-[10px] font-medium ${
                        chunk.index_state === "ready"
                          ? "bg-teal-500/15 text-teal-300"
                          : chunk.index_state === "failed"
                          ? "bg-rose-500/15 text-rose-300"
                          : "bg-amber-500/15 text-amber-300"
                      }`}
                    >
                      {chunk.index_state}
                    </span>
                    {chunk.is_parent && (
                      <span className="rounded-full bg-indigo-500/20 px-2.5 py-0.5 font-mono text-[10px] text-indigo-200">
                        parent
                      </span>
                    )}
                  </div>

                  <div className="flex items-center gap-4">
                    {/* Visual token budget meter */}
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-[10px] text-slate-400">
                        {chunk.token_count}/440 tok
                      </span>
                      <div className="h-1.5 w-16 overflow-hidden rounded-full bg-slate-800">
                        <div
                          className={`h-full rounded-full ${
                            pct > 90
                              ? "bg-amber-400"
                              : "bg-gradient-to-r from-cyan-400 to-violet-400"
                          }`}
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                    </div>

                    <button
                      type="button"
                      onClick={() => onOpenEvidence(chunk.record_id)}
                      className="inline-flex items-center gap-1 rounded-full border border-cyan-400/30 bg-cyan-500/10 px-3 py-1 text-[11px] font-medium text-cyan-200 hover:bg-cyan-500/20"
                    >
                      <ExternalLink className="h-3 w-3" />
                      Evidence
                    </button>
                  </div>
                </div>

                <div className="space-y-3 p-5">
                  <div className="flex flex-wrap gap-x-5 gap-y-1 font-mono text-[10px] text-slate-500">
                    <span>
                      chunk: <span className="text-slate-300">{chunk.chunk_id.slice(0, 8)}</span>
                    </span>
                    <span>
                      record: <span className="text-slate-300">{chunk.record_id.slice(0, 8)}</span>
                    </span>
                    <span>
                      rev: <span className="text-slate-300">{chunk.revision_id.slice(0, 8)}</span>
                    </span>
                    {chunk.parent_chunk_id && (
                      <span>
                        parent: <span className="text-indigo-300">{chunk.parent_chunk_id.slice(0, 8)}</span>
                      </span>
                    )}
                    <span>{embeddingMeta}</span>
                    {chunk.entity_keys.length > 0 && (
                      <span className="text-amber-300">
                        entities: {chunk.entity_keys.join(", ")}
                      </span>
                    )}
                  </div>

                  <div
                    className={`grid gap-3 ${
                      viewMode === "compare" ? "lg:grid-cols-2" : "grid-cols-1"
                    }`}
                  >
                    {(viewMode === "compare" || viewMode === "raw") && (
                      <div className="overflow-hidden rounded-2xl border border-slate-800 bg-[#060911]">
                        <div className="border-b border-slate-800/80 bg-slate-900/50 px-3.5 py-2 font-mono text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                          Original Source Text
                        </div>
                        <pre className="max-h-56 overflow-y-auto whitespace-pre-wrap break-words p-3.5 font-mono text-xs leading-relaxed text-slate-300">
                          {chunk.raw_text}
                        </pre>
                      </div>
                    )}

                    {(viewMode === "compare" || viewMode === "enriched") && (
                      <div className="overflow-hidden rounded-2xl border border-cyan-400/25 bg-[#060d17]">
                        <div className="border-b border-cyan-400/15 bg-cyan-500/10 px-3.5 py-2 font-mono text-[10px] font-semibold uppercase tracking-wider text-cyan-300">
                          Contextually Enriched Embedding Text
                        </div>
                        <pre className="max-h-56 overflow-y-auto whitespace-pre-wrap break-words p-3.5 font-mono text-xs leading-relaxed text-cyan-50/90">
                          {chunk.embedding_text}
                        </pre>
                      </div>
                    )}
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}

      {/* Pagination */}
      <div className="flex items-center justify-between border-t border-slate-800/80 pt-4 font-mono text-xs text-slate-400">
        <span>
          {total === 0 ? 0 : offset + 1}–{Math.min(offset + PAGE_SIZE, total)} of {total} chunks
        </span>
        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={offset === 0 || loading}
            onClick={() => setOffset((o) => Math.max(0, o - PAGE_SIZE))}
            className="inline-flex items-center gap-1 rounded-full border border-slate-700 bg-slate-900/80 px-3.5 py-1.5 text-slate-200 hover:border-cyan-400/50 disabled:opacity-40"
          >
            <ChevronLeft className="h-3.5 w-3.5" />
            Previous
          </button>
          <button
            type="button"
            disabled={offset + PAGE_SIZE >= total || loading}
            onClick={() => setOffset((o) => o + PAGE_SIZE)}
            className="inline-flex items-center gap-1 rounded-full border border-slate-700 bg-slate-900/80 px-3.5 py-1.5 text-slate-200 hover:border-cyan-400/50 disabled:opacity-40"
          >
            Next
            <ChevronRight className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </div>
  );
}
