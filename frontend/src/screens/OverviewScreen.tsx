import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  ArrowUpRight,
  CheckCircle2,
  Cpu,
  Database,
  FileText,
  GitBranch,
  KanbanSquare,
  Layers,
  MessageSquare,
  RefreshCw,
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
      setError(err instanceof Error ? err.message : "Failed to load control tower telemetry");
    } finally {
      setLoading(false);
    }
  }, [token, workspaceId, onAuthExpired]);

  useEffect(() => {
    void load();
  }, [load]);

  const totalChunks = overview?.chunk_counts.total ?? 0;
  const readyPct =
    totalChunks > 0
      ? Math.round(((overview?.chunk_counts.ready ?? 0) / totalChunks) * 100)
      : 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-800/90 bg-gradient-to-r from-slate-900/90 via-[#0d1527] to-slate-900/90 px-6 py-5">
        <div>
          <h1 className="font-display text-2xl font-bold tracking-tight text-white">
            Control Tower
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Live repository inventory, segment indexing progress, and local inference configuration.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void load()}
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-800/80 px-4 py-2 text-xs font-semibold text-slate-200 transition hover:border-cyan-500/40 hover:bg-slate-800 hover:text-white disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 text-cyan-400 ${loading ? "animate-spin" : ""}`} />
          Sync View
        </button>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-200"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
          <span>{error}</span>
        </div>
      )}

      {overview && (
        <>
          <section
            aria-label="Workspace metrics"
            className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4"
          >
            <div className="relative overflow-hidden rounded-2xl border border-slate-800 bg-slate-900/75 p-5 backdrop-blur-md">
              <div className="absolute inset-x-0 top-0 h-1 bg-gradient-to-r from-sky-400 to-cyan-400" />
              <div className="flex items-center justify-between text-xs font-medium text-slate-400">
                <span>Repository Specs</span>
                <div className="rounded-lg bg-sky-500/10 p-1.5 text-sky-400">
                  <FileText className="h-4 w-4" />
                </div>
              </div>
              <p className="mt-3 font-display text-3xl font-bold tracking-tight text-white tabular-nums">
                {overview.source_counts.github}
              </p>
              <p className="mt-1 text-[11px] text-slate-500">
                Policy docs &amp; architecture guides
              </p>
            </div>

            <div className="relative overflow-hidden rounded-2xl border border-slate-800 bg-slate-900/75 p-5 backdrop-blur-md">
              <div className="absolute inset-x-0 top-0 h-1 bg-gradient-to-r from-indigo-400 to-violet-400" />
              <div className="flex items-center justify-between text-xs font-medium text-slate-400">
                <span>Chat Threads &amp; Segments</span>
                <div className="rounded-lg bg-indigo-500/10 p-1.5 text-indigo-400">
                  <MessageSquare className="h-4 w-4" />
                </div>
              </div>
              <p className="mt-3 font-display text-3xl font-bold tracking-tight text-white tabular-nums">
                {overview.source_counts.teams_conversations}
                <span className="ml-2 font-sans text-xs font-normal text-slate-400">
                  ({overview.source_counts.teams_messages} segments)
                </span>
              </p>
              <p className="mt-1 text-[11px] text-slate-500">
                Standup pledges &amp; escalations
              </p>
            </div>

            <div className="relative overflow-hidden rounded-2xl border border-slate-800 bg-slate-900/75 p-5 backdrop-blur-md">
              <div className="absolute inset-x-0 top-0 h-1 bg-gradient-to-r from-amber-400 to-orange-400" />
              <div className="flex items-center justify-between text-xs font-medium text-slate-400">
                <span>Tracked Tickets</span>
                <div className="rounded-lg bg-amber-500/10 p-1.5 text-amber-400">
                  <KanbanSquare className="h-4 w-4" />
                </div>
              </div>
              <p className="mt-3 font-display text-3xl font-bold tracking-tight text-white tabular-nums">
                {overview.source_counts.jira}
              </p>
              <p className="mt-1 text-[11px] text-slate-500">
                Sprint tickets &amp; field transitions
              </p>
            </div>

            <div className="relative overflow-hidden rounded-2xl border border-slate-800 bg-slate-900/75 p-5 backdrop-blur-md">
              <div className="absolute inset-x-0 top-0 h-1 bg-gradient-to-r from-emerald-400 to-teal-400" />
              <div className="flex items-center justify-between text-xs font-medium text-slate-400">
                <span>Vector Segments</span>
                <div className="rounded-lg bg-emerald-500/10 p-1.5 text-emerald-400">
                  <Layers className="h-4 w-4" />
                </div>
              </div>
              <p className="mt-3 font-display text-3xl font-bold tracking-tight text-white tabular-nums">
                {overview.chunk_counts.total}
              </p>
              <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                <div
                  className="h-full rounded-full bg-gradient-to-r from-emerald-400 to-cyan-400 transition-all"
                  style={{ width: `${readyPct}%` }}
                />
              </div>
              <p className="mt-1.5 text-[11px] text-slate-400">
                Indexed: {overview.chunk_counts.ready} · Queued:{" "}
                {overview.chunk_counts.pending} · Errors: {overview.chunk_counts.failed}
              </p>
            </div>
          </section>

          <section className="grid gap-4 lg:grid-cols-12">
            <div className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/75 p-6 lg:col-span-7">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2.5 text-sm font-semibold text-white">
                  <div className="rounded-lg bg-cyan-500/10 p-1.5 text-cyan-400">
                    <Database className="h-4 w-4" />
                  </div>
                  Storage &amp; Hybrid Search Engine
                </div>
                <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-medium text-emerald-300">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  {readiness?.database.connected && readiness.database.pgvector_installed
                    ? "Operational"
                    : "Offline"}
                </span>
              </div>

              <dl className="grid grid-cols-1 gap-3 text-xs sm:grid-cols-2">
                <div className="rounded-xl border border-slate-800/80 bg-slate-950/60 p-3.5">
                  <dt className="text-[11px] text-slate-400">pgvector + SQL Engine</dt>
                  <dd className="mt-1 flex items-center gap-1.5 font-medium text-slate-100">
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                    {readiness?.database.connected && readiness.database.pgvector_installed
                      ? "Operational"
                      : "Offline"}
                  </dd>
                </div>
                <div className="rounded-xl border border-slate-800/80 bg-slate-950/60 p-3.5">
                  <dt className="text-[11px] text-slate-400">Dense Encoder</dt>
                  <dd className="mt-1 font-mono text-cyan-300">
                    {overview.runtime_config.dense_model} (
                    {overview.runtime_config.dense_dimension}d)
                  </dd>
                </div>
                <div className="rounded-xl border border-slate-800/80 bg-slate-950/60 p-3.5">
                  <dt className="text-[11px] text-slate-400">Cross-Encoder</dt>
                  <dd className="mt-1 font-mono text-indigo-300">
                    {overview.runtime_config.reranker_model}
                  </dd>
                </div>
                <div className="rounded-xl border border-slate-800/80 bg-slate-950/60 p-3.5">
                  <dt className="text-[11px] text-slate-400">
                    Retrieval Funnel Cutoffs
                  </dt>
                  <dd className="mt-1 font-mono text-slate-200">
                    Vector {overview.runtime_config.dense_top_k} · FTS{" "}
                    {overview.runtime_config.lexical_top_k} · Rerank{" "}
                    {overview.runtime_config.rerank_top_n} · Top{" "}
                    {overview.runtime_config.evidence_top_k}
                  </dd>
                </div>
              </dl>
            </div>

            <div className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/75 p-6 lg:col-span-5">
              <div className="flex items-center gap-2.5 text-sm font-semibold text-white">
                <div className="rounded-lg bg-indigo-500/10 p-1.5 text-indigo-400">
                  <Cpu className="h-4 w-4" />
                </div>
                Inference &amp; Runtime Profile
              </div>

              <dl className="grid grid-cols-2 gap-3 text-xs">
                <div className="rounded-xl border border-slate-800/80 bg-slate-950/60 p-3.5">
                  <dt className="text-[11px] text-slate-400">Model Vendor</dt>
                  <dd className="mt-1 font-semibold text-white capitalize">
                    {overview.runtime_config.llm_provider}
                  </dd>
                </div>
                <div className="rounded-xl border border-slate-800/80 bg-slate-950/60 p-3.5">
                  <dt className="text-[11px] text-slate-400">Active Model</dt>
                  <dd className="mt-1 truncate font-mono text-cyan-300">
                    {overview.runtime_config.llm_model}
                  </dd>
                </div>
                <div className="rounded-xl border border-slate-800/80 bg-slate-950/60 p-3.5">
                  <dt className="text-[11px] text-slate-400">Compute Tier</dt>
                  <dd className="mt-1 font-mono font-medium text-slate-200">
                    {overview.runtime_config.hardware_profile}
                  </dd>
                </div>
                <div className="rounded-xl border border-slate-800/80 bg-slate-950/60 p-3.5">
                  <dt className="text-[11px] text-slate-400">Risk Dossiers</dt>
                  <dd className="mt-1 font-semibold text-amber-300">
                    {overview.episode_count} compiled
                  </dd>
                </div>
              </dl>
            </div>
          </section>

          <section className="grid gap-4 lg:grid-cols-2">
            <div className="rounded-2xl border border-slate-800 bg-slate-900/75 p-6">
              <div className="mb-4 flex items-center justify-between">
                <div className="flex items-center gap-2.5 text-sm font-semibold text-white">
                  <div className="rounded-lg bg-amber-500/10 p-1.5 text-amber-400">
                    <GitBranch className="h-4 w-4" />
                  </div>
                  Active Risk Dossiers ({episodes.length})
                </div>
                <button
                  type="button"
                  onClick={onNavigateToEpisodes}
                  className="inline-flex items-center gap-1 rounded-lg border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-1 text-xs font-medium text-cyan-300 transition hover:bg-cyan-500/20"
                >
                  Inspect all
                  <ArrowUpRight className="h-3.5 w-3.5" />
                </button>
              </div>
              {episodes.length === 0 ? (
                <p className="rounded-xl border border-dashed border-slate-800 p-4 text-xs text-slate-400">
                  No risk dossiers have been compiled for this tenant yet.
                </p>
              ) : (
                <ul className="space-y-2 text-xs">
                  {episodes.slice(0, 6).map((ep) => (
                    <li
                      key={ep.episode_id}
                      className="flex items-center justify-between gap-3 rounded-xl border border-slate-800/80 bg-slate-950/60 px-3.5 py-2.5"
                    >
                      <div className="min-w-0">
                        <span className="font-mono font-semibold text-cyan-300">
                          {ep.issue_key}
                        </span>{" "}
                        <span className="truncate text-slate-200">{ep.title}</span>
                      </div>
                      <span className="shrink-0 rounded-full border border-slate-700 bg-slate-800 px-2.5 py-0.5 text-[11px] font-medium text-slate-300">
                        {ep.status}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className="rounded-2xl border border-slate-800 bg-slate-900/75 p-6">
              <h2 className="mb-4 text-sm font-semibold text-white">
                Pipeline Execution Log
              </h2>
              {overview.recent_jobs.length === 0 ? (
                <p className="rounded-xl border border-dashed border-slate-800 p-4 text-xs text-slate-400">
                  No pipeline runs recorded in this workspace yet.
                </p>
              ) : (
                <div className="overflow-x-auto rounded-xl border border-slate-800/80 bg-slate-950/60">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-800 text-slate-400">
                        <th className="px-3.5 py-2.5 font-medium">Pipeline</th>
                        <th className="px-3.5 py-2.5 font-medium">Outcome</th>
                        <th className="px-3.5 py-2.5 font-medium">Processed</th>
                        <th className="px-3.5 py-2.5 font-medium">Timestamp</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {overview.recent_jobs.slice(0, 6).map((job) => (
                        <tr key={job.job_id} className="hover:bg-slate-900/60">
                          <td className="px-3.5 py-2.5 font-mono text-slate-200">
                            {job.job_type}
                          </td>
                          <td className="px-3.5 py-2.5">
                            <span
                              className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${
                                job.status === "completed"
                                  ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                                  : job.status === "failed"
                                  ? "border-rose-500/30 bg-rose-500/10 text-rose-300"
                                  : "border-slate-700 bg-slate-800 text-slate-300"
                              }`}
                            >
                              {job.status}
                            </span>
                          </td>
                          <td className="px-3.5 py-2.5 font-mono text-slate-300">
                            {job.processed_items}/{job.total_items}
                          </td>
                          <td className="px-3.5 py-2.5 text-slate-400">
                            {formatTimestamp(job.finished_at ?? job.started_at)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </section>
        </>
      )}
    </div>
  );
}
