import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Loader2,
  RefreshCw,
  Zap,
} from "lucide-react";
import {
  ApiError,
  fetchJobStatus,
  fetchSources,
  startIngestion,
  type IngestionJobSummary,
  type JobOut,
  type SourceStatusOut,
  type SourceType,
} from "../api/client";
import { formatSourceLabel, formatTimestamp } from "../utils/sanitize";
import {
  getSourceTheme,
  SourceBadge,
  SourceIcon,
} from "../components/SourceBadge";

interface DataSourcesScreenProps {
  token: string;
  workspaceId: string;
  onAuthExpired: () => void;
  onDataUpdated: () => void;
}

export function DataSourcesScreen({
  token,
  workspaceId,
  onAuthExpired,
  onDataUpdated,
}: DataSourcesScreenProps) {
  const [sources, setSources] = useState<SourceStatusOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [ingestingSource, setIngestingSource] = useState<string | null>(null);
  const [lastJobs, setLastJobs] = useState<IngestionJobSummary[]>([]);
  const [jobDetails, setJobDetails] = useState<Record<string, JobOut>>({});
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const rows = await fetchSources(token, workspaceId);
      setSources(rows);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onAuthExpired();
      }
      setError(err instanceof Error ? err.message : "Failed to load data sources");
    } finally {
      setLoading(false);
    }
  }, [token, workspaceId, onAuthExpired]);

  useEffect(() => {
    setLastJobs([]);
    setJobDetails({});
    void load();
  }, [load]);

  const handleIngest = async (sourceTypes: SourceType[], label: string) => {
    setIngestingSource(label);
    setError(null);
    try {
      const resp = await startIngestion(token, workspaceId, sourceTypes);
      setLastJobs(resp.jobs);
      const fetched: Record<string, JobOut> = {};
      for (const j of resp.jobs) {
        try {
          fetched[j.job_id] = await fetchJobStatus(token, workspaceId, j.job_id);
        } catch {
          // ignore secondary status fetch failure
        }
      }
      setJobDetails(fetched);
      await load();
      onDataUpdated();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onAuthExpired();
      }
      setError(err instanceof Error ? err.message : "Ingestion failed");
    } finally {
      setIngestingSource(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="font-mono text-[10px] font-semibold uppercase tracking-[0.2em] text-cyan-400">
            Ingestion Pipeline
          </p>
          <h1 className="font-display mt-1 text-3xl font-bold tracking-tight text-white">
            Data Sources
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Manage connector telemetry and run authorized workspace synchronizations.
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={() => void load()}
            disabled={loading || ingestingSource !== null}
            className="inline-flex items-center gap-1.5 rounded-full border border-slate-700 bg-slate-900/80 px-4 py-2 text-xs font-medium text-slate-200 hover:border-cyan-400/50 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
          <button
            type="button"
            onClick={() => void handleIngest(["github", "teams", "jira"], "all")}
            disabled={ingestingSource !== null}
            className="inline-flex items-center gap-1.5 rounded-full bg-gradient-to-r from-cyan-400 to-indigo-500 px-4 py-2 text-xs font-bold text-slate-950 shadow-[0_0_20px_-6px_rgba(34,211,238,0.65)] transition-transform hover:scale-[1.02] disabled:opacity-50"
          >
            {ingestingSource === "all" ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Zap className="h-3.5 w-3.5" />
            )}
            Sync All Sources
          </button>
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

      {/* Horizontal Connector Strips */}
      <div className="space-y-4">
        {sources.map((src) => {
          const isLiveUnverified = src.mode === "live_unverified";
          const theme = getSourceTheme(src.source_type);
          const syncState = src.last_error
            ? "Error"
            : src.record_count > 0
            ? "Synchronized"
            : "Not ingested";

          return (
            <section
              key={src.source_type}
              className={`glass-panel glass-panel-hover flex flex-col gap-5 rounded-3xl border-l-4 p-5 lg:flex-row lg:items-center lg:justify-between ${theme.accentBorder}`}
            >
              <div className="flex items-center gap-4">
                <div
                  className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl border ${theme.softBg}`}
                >
                  <SourceIcon sourceType={src.source_type} className={`h-5 w-5 ${theme.icon}`} />
                </div>
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="font-display text-lg font-semibold text-white">
                      {formatSourceLabel(src.source_type)} Connector
                    </h2>
                    <span
                      className={`rounded-full border px-2.5 py-0.5 font-mono text-[10px] font-medium ${
                        isLiveUnverified
                          ? "border-amber-400/35 bg-amber-500/12 text-amber-200"
                          : "border-teal-400/35 bg-teal-500/12 text-teal-200"
                      }`}
                    >
                      {src.mode === "fixture" ? "local" : src.mode}
                    </span>
                  </div>
                  <div className="mt-1 flex items-center gap-2 text-xs text-slate-400">
                    <span
                      className={`h-1.5 w-1.5 rounded-full ${
                        src.last_error
                          ? "bg-rose-400"
                          : src.record_count > 0
                          ? "bg-teal-400 animate-pulse"
                          : "bg-slate-600"
                      }`}
                    />
                    <span>{syncState}</span>
                    <span className="text-slate-600">·</span>
                    <SourceBadge sourceType={src.source_type} />
                  </div>
                </div>
              </div>

              <div className="grid flex-1 grid-cols-2 gap-3 sm:grid-cols-3 lg:max-w-xl">
                <div className="rounded-2xl border border-slate-800/80 bg-slate-950/60 px-3.5 py-2.5">
                  <div className="font-mono text-[10px] uppercase tracking-wider text-slate-500">
                    Records
                  </div>
                  <div className="font-display mt-0.5 text-xl font-bold text-white">
                    {src.record_count}
                  </div>
                </div>
                <div className="rounded-2xl border border-slate-800/80 bg-slate-950/60 px-3.5 py-2.5">
                  <div className="font-mono text-[10px] uppercase tracking-wider text-slate-500">
                    Last Sync
                  </div>
                  <div className="mt-1 truncate text-xs font-medium text-slate-200">
                    {formatTimestamp(src.last_success_at)}
                  </div>
                </div>
                <div className="col-span-2 rounded-2xl border border-slate-800/80 bg-slate-950/60 px-3.5 py-2.5 sm:col-span-1">
                  <div className="font-mono text-[10px] uppercase tracking-wider text-slate-500">
                    Schedule
                  </div>
                  <div className="mt-1 truncate text-xs font-medium text-slate-200">
                    {src.enabled === false
                      ? "Disabled"
                      : src.next_run_at
                      ? formatTimestamp(src.next_run_at)
                      : "Manual"}
                  </div>
                </div>
              </div>

              <div className="flex flex-col gap-2 lg:w-44">
                <button
                  type="button"
                  onClick={() =>
                    void handleIngest([src.source_type], src.source_type)
                  }
                  disabled={ingestingSource !== null}
                  className="inline-flex w-full items-center justify-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900/90 px-4 py-2.5 text-xs font-semibold text-slate-100 transition-colors hover:border-cyan-400/50 hover:text-cyan-200 disabled:opacity-50"
                >
                  {ingestingSource === src.source_type && (
                    <Loader2 className="h-3.5 w-3.5 animate-spin text-cyan-400" />
                  )}
                  Sync {formatSourceLabel(src.source_type)}
                </button>
                {src.last_error && (
                  <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-2 text-[11px] text-rose-200">
                    {src.last_error}
                  </div>
                )}
              </div>
            </section>
          );
        })}
      </div>

      {lastJobs.length > 0 && (
        <div className="glass-panel rounded-3xl p-6 space-y-4">
          <div className="flex items-center gap-2 text-sm font-semibold text-white">
            <CheckCircle2 className="h-4 w-4 text-teal-400" />
            <span className="font-display">Latest Ingestion Job Telemetry</span>
          </div>
          <div className="overflow-x-auto rounded-2xl border border-slate-800 bg-[#060911]">
            <table className="w-full text-left font-mono text-xs">
              <thead className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-4 py-3 font-medium">Source</th>
                  <th className="px-4 py-3 font-medium">Mode</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 font-medium">Records</th>
                  <th className="px-4 py-3 font-medium">New Revs</th>
                  <th className="px-4 py-3 font-medium">Tombstones</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70 text-slate-200">
                {lastJobs.map((j) => {
                  const detail = jobDetails[j.job_id];
                  return (
                    <tr key={j.job_id} className="hover:bg-slate-900/50">
                      <td className="px-4 py-3 font-semibold capitalize text-white">
                        {j.source_type}
                      </td>
                      <td className="px-4 py-3 text-slate-400">{j.mode}</td>
                      <td className="px-4 py-3 text-teal-300">
                        {detail?.status ?? j.status}
                      </td>
                      <td className="px-4 py-3">{j.total_records}</td>
                      <td className="px-4 py-3 text-cyan-300">{j.new_revisions}</td>
                      <td className="px-4 py-3 text-slate-400">{j.tombstoned_records}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
