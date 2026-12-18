import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Loader2,
  RefreshCw,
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
import { SourceBadge } from "../components/SourceBadge";

interface DataSourcesScreenProps {
  token: string;
  workspaceId: string;
  onAuthExpired: () => void;
  onDataUpdated: () => void;
}

const CONNECTOR_ACCENTS: Record<SourceType, string> = {
  github: "from-sky-400 to-cyan-400",
  teams: "from-indigo-400 to-violet-400",
  jira: "from-amber-400 to-orange-400",
};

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
      setError(err instanceof Error ? err.message : "Failed to load feed adapters");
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
      setError(err instanceof Error ? err.message : "Ingest pipeline failed");
    } finally {
      setIngestingSource(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-800/90 bg-slate-900/75 px-6 py-5">
        <div>
          <h1 className="font-display text-2xl font-bold tracking-tight text-white">
            Ingest Pipelines
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Manage feed adapters and trigger incremental workspace indexing.
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={() => void load()}
            disabled={loading || ingestingSource !== null}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-800/80 px-3.5 py-2 text-xs font-semibold text-slate-200 transition hover:border-slate-600 hover:bg-slate-800 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 text-cyan-400 ${loading ? "animate-spin" : ""}`} />
            Reload
          </button>
          <button
            type="button"
            onClick={() => void handleIngest(["github", "teams", "jira"], "all")}
            disabled={ingestingSource !== null}
            className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-cyan-500 to-indigo-500 px-4 py-2 text-xs font-bold text-slate-950 shadow-[0_0_20px_rgba(6,182,212,0.2)] transition hover:brightness-110 disabled:opacity-50"
          >
            {ingestingSource === "all" && (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            )}
            Ingest All Feeds
          </button>
        </div>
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

      <div className="grid gap-4 md:grid-cols-3">
        {sources.map((src) => {
          const isLiveUnverified = src.mode === "live_unverified";
          const accent = CONNECTOR_ACCENTS[src.source_type] ?? "from-cyan-400 to-indigo-400";
          return (
            <div
              key={src.source_type}
              className="relative flex flex-col justify-between space-y-5 overflow-hidden rounded-2xl border border-slate-800 bg-slate-900/75 p-6"
            >
              <div className={`absolute inset-x-0 top-0 h-1 bg-gradient-to-r ${accent}`} />
              <div className="space-y-4">
                <div className="flex items-center justify-between gap-2">
                  <SourceBadge sourceType={src.source_type} />
                  <span
                    className={`rounded-full border px-2.5 py-0.5 font-mono text-[11px] font-medium ${
                      isLiveUnverified
                        ? "border-amber-500/30 bg-amber-500/10 text-amber-300"
                        : "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                    }`}
                  >
                    {src.mode === "fixture" ? "local" : src.mode}
                  </span>
                </div>

                <h2 className="font-display text-lg font-semibold text-white">
                  {formatSourceLabel(src.source_type)} Adapter
                </h2>

                <dl className="space-y-2.5 rounded-xl border border-slate-800/80 bg-slate-950/60 p-4 text-xs text-slate-400">
                  <div className="flex justify-between">
                    <dt>Indexed records</dt>
                    <dd className="font-mono font-semibold text-white">{src.record_count}</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt>Last completed run</dt>
                    <dd className="text-slate-200">
                      {formatTimestamp(src.last_success_at)}
                    </dd>
                  </div>
                  <div className="flex justify-between">
                    <dt>Schedule</dt>
                    <dd className="text-slate-200">
                      {src.enabled === false
                        ? "Disabled"
                        : src.next_run_at
                        ? formatTimestamp(src.next_run_at)
                        : "On-demand"}
                    </dd>
                  </div>
                  <div className="flex justify-between">
                    <dt>Feed health</dt>
                    <dd
                      className={`font-semibold ${
                        src.last_error
                          ? "text-rose-400"
                          : src.record_count > 0
                          ? "text-emerald-300"
                          : "text-slate-300"
                      }`}
                    >
                      {src.last_error
                        ? "Fault"
                        : src.record_count > 0
                        ? "Active"
                        : "Awaiting ingest"}
                    </dd>
                  </div>
                </dl>

                {src.last_error && (
                  <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-200">
                    {src.last_error}
                  </div>
                )}
              </div>

              <button
                type="button"
                onClick={() =>
                  void handleIngest([src.source_type], src.source_type)
                }
                disabled={ingestingSource !== null}
                className="inline-flex w-full items-center justify-center gap-1.5 rounded-xl border border-slate-700 bg-slate-800/80 px-4 py-2.5 text-xs font-semibold text-slate-100 transition hover:border-cyan-500/40 hover:bg-slate-800 hover:text-white disabled:opacity-50"
              >
                {ingestingSource === src.source_type && (
                  <Loader2 className="h-3.5 w-3.5 animate-spin text-cyan-400" />
                )}
                Run {formatSourceLabel(src.source_type)} Ingest
              </button>
            </div>
          );
        })}
      </div>

      {lastJobs.length > 0 && (
        <div className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/75 p-6">
          <div className="flex items-center gap-2 text-sm font-semibold text-white">
            <CheckCircle2 className="h-4 w-4 text-emerald-400" />
            Recent Ingestion Batch Summary
          </div>
          <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-950/60">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400">
                  <th className="px-4 py-3 font-medium">Feed</th>
                  <th className="px-4 py-3 font-medium">Source Mode</th>
                  <th className="px-4 py-3 font-medium">State</th>
                  <th className="px-4 py-3 font-medium">Records</th>
                  <th className="px-4 py-3 font-medium">Revisions Added</th>
                  <th className="px-4 py-3 font-medium">Archived</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {lastJobs.map((j) => {
                  const detail = jobDetails[j.job_id];
                  return (
                    <tr key={j.job_id} className="hover:bg-slate-900/50">
                      <td className="px-4 py-3 font-semibold text-white capitalize">
                        {j.source_type}
                      </td>
                      <td className="px-4 py-3 font-mono text-slate-300">{j.mode}</td>
                      <td className="px-4 py-3 text-emerald-300">
                        {detail?.status ?? j.status}
                      </td>
                      <td className="px-4 py-3 font-mono text-slate-200">{j.total_records}</td>
                      <td className="px-4 py-3 font-mono text-cyan-300">{j.new_revisions}</td>
                      <td className="px-4 py-3 font-mono text-slate-300">{j.tombstoned_records}</td>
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
