import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  ArrowUpRight,
  CheckCircle2,
  Cpu,
  Database,
  FileCode2,
  GitBranch,
  KanbanSquare,
  Layers,
  MessageSquare,
  RefreshCw,
  Terminal,
} from "lucide-react";
import {
  ApiError,
  fetchEpisodes,
  fetchOverview,
  type EpisodeOut,
  type OverviewOut,
  type ReadinessResponse,
} from "../api/client";
import { formatTimestamp } from "../utils/sanitize";

interface OverviewScreenProps {
  token: string;
  workspaceId: string;
  readiness: ReadinessResponse | null;
  onAuthExpired: () => void;
  onNavigateToEpisodes: () => void;
}

export function OverviewScreen({
  token,
  workspaceId,
  readiness,
  onAuthExpired,
  onNavigateToEpisodes,
}: OverviewScreenProps) {
  const [overview, setOverview] = useState<OverviewOut | null>(null);
  const [episodes, setEpisodes] = useState<EpisodeOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [ov, eps] = await Promise.all([
        fetchOverview(token, workspaceId),
        fetchEpisodes(token, { workspaceId }),
      ]);
      setOverview(ov);
      setEpisodes(eps);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onAuthExpired();
      }
      setOverview(null);
      setEpisodes([]);
      setError(err instanceof Error ? err.message : "Failed to load overview");
    } finally {
      setLoading(false);
    }
  }, [token, workspaceId, onAuthExpired]);

  useEffect(() => {
    void load();
  }, [load]);

  const totalChunks = overview?.chunk_counts.total ?? 0;
  const readyChunks = overview?.chunk_counts.ready ?? 0;
  const readyPct = totalChunks > 0 ? Math.round((readyChunks / totalChunks) * 100) : 0;

  const ghCount = overview?.source_counts.github ?? 0;
  const tmCount = overview?.source_counts.teams_conversations ?? 0;
  const jrCount = overview?.source_counts.jira ?? 0;
  const srcSum = Math.max(1, ghCount + tmCount + jrCount);

  const ringRadius = 42;
  const ringCirc = 2 * Math.PI * ringRadius;
  const ringOffset = ringCirc - (readyPct / 100) * ringCirc;

  const sc = (overview?.source_counts ?? {}) as Record<string, number>;

  return (
    <div className="space-y-6">
      {/* Header strip */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="font-mono text-[10px] font-semibold uppercase tracking-[0.2em] text-cyan-400">
            Telemetry Deck · {workspaceId}
          </p>
          <h1 className="font-display mt-1 text-3xl font-bold tracking-tight text-white">
            Overview
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Real-time snapshot of unified source records, vector readiness, and delivery episodes.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void load()}
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-full border border-slate-700/80 bg-slate-900/80 px-4 py-2 text-xs font-medium text-slate-200 transition-colors hover:border-cyan-400/50 hover:text-cyan-200 disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh telemetry
        </button>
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

      {overview && (
        <>
          {/* Asymmetric Hero Bento Row: Readiness Ring + Source Distribution */}
          <section
            aria-label="Workspace metrics"
            className="grid gap-5 lg:grid-cols-12"
          >
            {/* Left hero gauge panel */}
            <div className="glass-panel flex items-center justify-between gap-5 rounded-3xl p-6 lg:col-span-5">
              <div className="space-y-2">
                <div className="inline-flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-[0.16em] text-teal-300">
                  <Layers className="h-3.5 w-3.5" />
                  Indexed Chunks
                </div>
                <div className="font-display text-5xl font-bold tracking-tight text-white">
                  {overview.chunk_counts.total}
                </div>
                <div className="flex flex-wrap items-center gap-2 pt-1 font-mono text-[11px]">
                  <span className="rounded-md bg-teal-500/15 px-2 py-0.5 text-teal-300">
                    Ready: {overview.chunk_counts.ready}
                  </span>
                  <span className="rounded-md bg-amber-500/15 px-2 py-0.5 text-amber-300">
                    Pending: {overview.chunk_counts.pending}
                  </span>
                  <span className="rounded-md bg-rose-500/15 px-2 py-0.5 text-rose-300">
                    Failed: {overview.chunk_counts.failed}
                  </span>
                </div>
              </div>

              <div className="relative h-28 w-28 shrink-0">
                <svg className="h-28 w-28 -rotate-90" viewBox="0 0 100 100">
                  <circle
                    cx="50"
                    cy="50"
                    r={ringRadius}
                    fill="none"
                    stroke="rgba(51,65,85,0.6)"
                    strokeWidth="8"
                  />
                  <circle
                    cx="50"
                    cy="50"
                    r={ringRadius}
                    fill="none"
                    stroke="url(#readyGrad)"
                    strokeWidth="8"
                    strokeLinecap="round"
                    strokeDasharray={ringCirc}
                    strokeDashoffset={ringOffset}
                  />
                  <defs>
                    <linearGradient id="readyGrad" x1="0%" y1="0%" x2="100%" y2="0%">
                      <stop offset="0%" stopColor="#22d3ee" />
                      <stop offset="100%" stopColor="#2dd4bf" />
                    </linearGradient>
                  </defs>
                </svg>
                <div className="absolute inset-0 flex flex-col items-center justify-center">
                  <span className="font-display text-xl font-bold text-white">
                    {readyPct}%
                  </span>
                  <span className="font-mono text-[9px] uppercase tracking-widest text-slate-400">
                    Ready
                  </span>
                </div>
              </div>
            </div>

            {/* Right source distribution + 3-source signal tiles */}
            <div className="glass-panel flex flex-col justify-between gap-4 rounded-3xl p-6 lg:col-span-7">
              <div className="space-y-2.5">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-mono text-[10px] font-semibold uppercase tracking-[0.16em] text-slate-400">
                    Source Mix
                  </span>
                  <span className="font-mono text-[11px] text-slate-300">
                    {ghCount + tmCount + jrCount} primary records
                  </span>
                </div>
                <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-slate-800/90">
                  <div
                    className="h-full bg-gradient-to-r from-violet-500 to-indigo-400 transition-all"
                    style={{ width: `${(ghCount / srcSum) * 100}%` }}
                  />
                  <div
                    className="h-full bg-gradient-to-r from-cyan-400 to-sky-400 transition-all"
                    style={{ width: `${(tmCount / srcSum) * 100}%` }}
                  />
                  <div
                    className="h-full bg-gradient-to-r from-amber-400 to-orange-400 transition-all"
                    style={{ width: `${(jrCount / srcSum) * 100}%` }}
                  />
                </div>
              </div>

              <div className="grid gap-3 sm:grid-cols-3">
                <div className="rounded-2xl border border-violet-400/20 bg-violet-500/8 p-3.5">
                  <div className="flex items-center gap-2 text-[11px] font-medium text-violet-200">
                    <FileCode2 className="h-3.5 w-3.5 text-violet-300" />
                    GitHub Documents
                  </div>
                  <p className="font-display mt-2 text-2xl font-bold text-white">
                    {overview.source_counts.github}
                  </p>
                  <p className="mt-1 font-mono text-[10px] text-violet-200/70">
                    {sc.github_commits ?? 0} commits · {sc.github_prs ?? 0} PRs · {sc.github_deployments ?? 0} deploys
                  </p>
                </div>

                <div className="rounded-2xl border border-cyan-400/20 bg-cyan-500/8 p-3.5">
                  <div className="flex items-center gap-2 text-[11px] font-medium text-cyan-200">
                    <MessageSquare className="h-3.5 w-3.5 text-cyan-300" />
                    Teams Conversations
                  </div>
                  <p className="font-display mt-2 text-2xl font-bold text-white">
                    {overview.source_counts.teams_conversations}
                  </p>
                  <p className="mt-1 font-mono text-[10px] text-cyan-200/70">
                    {overview.source_counts.teams_messages} indexed chunks
                  </p>
                </div>

                <div className="rounded-2xl border border-amber-400/20 bg-amber-500/8 p-3.5">
                  <div className="flex items-center gap-2 text-[11px] font-medium text-amber-200">
                    <KanbanSquare className="h-3.5 w-3.5 text-amber-300" />
                    Jira Issues
                  </div>
                  <p className="font-display mt-2 text-2xl font-bold text-white">
                    {overview.source_counts.jira}
                  </p>
                  <p className="mt-1 font-mono text-[10px] text-amber-200/70">
                    {sc.jira_comments ?? 0} comments · {sc.jira_attachments_completed ?? 0}/{sc.jira_attachments ?? 0} OCR
                  </p>
                </div>
              </div>
            </div>
          </section>

          {/* Compact Runtime Telemetry Ribbon */}
          <section className="glass-panel rounded-3xl p-5">
            <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
              <div className="flex items-start gap-3">
                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-teal-400/25 bg-teal-500/10 text-teal-300">
                  <Database className="h-4 w-4" />
                </div>
                <div className="min-w-0">
                  <div className="font-mono text-[10px] uppercase tracking-wider text-slate-400">
                    PostgreSQL + pgvector
                  </div>
                  <div className="mt-0.5 flex items-center gap-1.5 text-xs font-semibold text-white">
                    <CheckCircle2 className="h-3.5 w-3.5 text-teal-400" />
                    {readiness?.database.connected && readiness.database.pgvector_installed
                      ? "Connected & ready"
                      : "Unavailable"}
                  </div>
                </div>
              </div>

              <div className="flex items-start gap-3">
                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-cyan-400/25 bg-cyan-500/10 text-cyan-300">
                  <Layers className="h-4 w-4" />
                </div>
                <div className="min-w-0">
                  <div className="font-mono text-[10px] uppercase tracking-wider text-slate-400">
                    Dense Embeddings
                  </div>
                  <div className="mt-0.5 truncate font-mono text-xs text-slate-100">
                    {overview.runtime_config.dense_model} ({overview.runtime_config.dense_dimension}d)
                  </div>
                </div>
              </div>

              <div className="flex items-start gap-3">
                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-indigo-400/25 bg-indigo-500/10 text-indigo-300">
                  <Cpu className="h-4 w-4" />
                </div>
                <div className="min-w-0">
                  <div className="font-mono text-[10px] uppercase tracking-wider text-slate-400">
                    Reranker &amp; Top-K
                  </div>
                  <div className="mt-0.5 truncate font-mono text-xs text-slate-100">
                    {overview.runtime_config.dense_top_k}/{overview.runtime_config.lexical_top_k} → {overview.runtime_config.rerank_top_n} → {overview.runtime_config.evidence_top_k}
                  </div>
                </div>
              </div>

              <div className="flex items-start gap-3">
                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-violet-400/25 bg-violet-500/10 text-violet-300">
                  <GitBranch className="h-4 w-4" />
                </div>
                <div className="min-w-0">
                  <div className="font-mono text-[10px] uppercase tracking-wider text-slate-400">
                    Synthesis Engine
                  </div>
                  <div className="mt-0.5 truncate font-mono text-xs text-violet-200">
                    {overview.runtime_config.llm_provider} · {overview.runtime_config.llm_model}
                  </div>
                </div>
              </div>
            </div>
          </section>

          {/* Bottom Split: Episodes Deck + Terminal Job Log */}
          <section className="grid gap-5 lg:grid-cols-12">
            <div className="glass-panel rounded-3xl p-6 lg:col-span-7">
              <div className="mb-4 flex items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  <GitBranch className="h-4 w-4 text-cyan-300" />
                  <h2 className="font-display text-sm font-semibold text-white">
                    Delivery Episodes ({episodes.length})
                  </h2>
                </div>
                <button
                  type="button"
                  onClick={onNavigateToEpisodes}
                  className="inline-flex items-center gap-1 rounded-full border border-cyan-400/30 bg-cyan-500/10 px-3 py-1 text-[11px] font-medium text-cyan-200 transition-colors hover:bg-cyan-500/20"
                >
                  Open deck
                  <ArrowUpRight className="h-3 w-3" />
                </button>
              </div>

              {episodes.length === 0 ? (
                <p className="rounded-2xl border border-slate-800/80 bg-slate-950/50 p-4 text-xs text-slate-400">
                  No delivery episodes computed yet for this workspace.
                </p>
              ) : (
                <div className="grid gap-2.5 sm:grid-cols-2">
                  {episodes.slice(0, 6).map((ep) => (
                    <button
                      key={ep.episode_id}
                      type="button"
                      onClick={onNavigateToEpisodes}
                      className="group rounded-2xl border border-slate-800/90 bg-slate-950/55 p-3.5 text-left transition-all hover:border-cyan-400/40 hover:bg-slate-900/75"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono text-xs font-semibold text-amber-300">
                          {ep.issue_key}
                        </span>
                        <span className="rounded-full border border-slate-700 bg-slate-900 px-2 py-0.5 text-[10px] font-medium text-slate-300">
                          {ep.status}
                        </span>
                      </div>
                      <p className="mt-1.5 line-clamp-2 text-xs text-slate-300 group-hover:text-white">
                        {ep.title}
                      </p>
                    </button>
                  ))}
                </div>
              )}
            </div>

            <div className="glass-panel flex flex-col rounded-3xl p-6 lg:col-span-5">
              <div className="mb-4 flex items-center gap-2">
                <Terminal className="h-4 w-4 text-indigo-300" />
                <h2 className="font-display text-sm font-semibold text-white">
                  Recent Job Log
                </h2>
              </div>

              {overview.recent_jobs.length === 0 ? (
                <div className="rounded-2xl border border-slate-800/80 bg-[#060911] p-4 font-mono text-xs text-slate-500">
                  &gt; awaiting ingestion jobs...
                </div>
              ) : (
                <div className="flex-1 space-y-2 rounded-2xl border border-slate-800/90 bg-[#060911] p-3 font-mono text-[11px]">
                  {overview.recent_jobs.slice(0, 6).map((job) => (
                    <div
                      key={job.job_id}
                      className="flex items-center justify-between gap-2 rounded-lg border border-slate-800/60 bg-slate-900/50 px-3 py-2"
                    >
                      <div className="min-w-0">
                        <div className="truncate text-slate-200">{job.job_type}</div>
                        <div className="text-[10px] text-slate-500">
                          {formatTimestamp(job.finished_at ?? job.started_at)}
                        </div>
                      </div>
                      <div className="flex shrink-0 items-center gap-2">
                        <span className="text-slate-400">
                          {job.processed_items}/{job.total_items}
                        </span>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                            job.status === "completed"
                              ? "bg-teal-500/15 text-teal-300"
                              : job.status === "failed"
                              ? "bg-rose-500/15 text-rose-300"
                              : "bg-slate-700/50 text-slate-300"
                          }`}
                        >
                          {job.status}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </section>
        </>
      )}
    </div>
  );
}
