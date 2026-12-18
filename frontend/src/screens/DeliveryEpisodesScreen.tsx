import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  ExternalLink,
  GitBranch,
  Loader2,
  ShieldAlert,
} from "lucide-react";
import {
  ApiError,
  fetchEpisodes,
  type EpisodeOut,
  type EpisodeTextOrObject,
} from "../api/client";
import { formatTimestamp } from "../utils/sanitize";
import { SourceBadge } from "../components/SourceBadge";

interface DeliveryEpisodesScreenProps {
  token: string;
  workspaceId: string;
  onOpenEvidence: (recordId: string) => void;
  onAuthExpired: () => void;
}

function itemText(item: EpisodeTextOrObject): string {
  if (typeof item === "string") return item;
  if (item.text) return item.text;
  if (item.description) return item.description;
  if (item.title) return item.title;
  if (item.excerpt) return item.excerpt;
  if (item.event) return item.event;
  if (item.type && item.target_key) return `${item.type}: ${item.target_key}`;
  if (item.field) {
    return `${item.field}: ${item.from ?? "—"} → ${item.to ?? "—"}${
      item.actor ? ` (${item.actor})` : ""
    }`;
  }
  return JSON.stringify(item);
}

export function DeliveryEpisodesScreen({
  token,
  workspaceId,
  onOpenEvidence,
  onAuthExpired,
}: DeliveryEpisodesScreenProps) {
  const [episodes, setEpisodes] = useState<EpisodeOut[]>([]);
  const [issueFilter, setIssueFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const rows = await fetchEpisodes(token, {
        workspaceId,
        issueKey: issueFilter,
      });
      setEpisodes(rows);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onAuthExpired();
      }
      setError(err instanceof Error ? err.message : "Failed to load risk dossiers");
    } finally {
      setLoading(false);
    }
  }, [token, workspaceId, issueFilter, onAuthExpired]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-800/90 bg-slate-900/75 px-6 py-5">
        <div>
          <h1 className="font-display text-2xl font-bold tracking-tight text-white">
            Risk Dossiers
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Consolidated ticket health combining Jira state, chat commitments, and engineering specs.
          </p>
        </div>

        <div className="w-full sm:w-64">
          <label htmlFor="episode-issue-filter" className="sr-only">
            Filter by ticket key
          </label>
          <input
            id="episode-issue-filter"
            type="text"
            value={issueFilter}
            onChange={(e) => setIssueFilter(e.target.value)}
            placeholder="Search ticket key (e.g. PAY-104)"
            className="w-full rounded-xl border border-slate-700 bg-slate-950/90 px-3.5 py-2 text-xs text-slate-100 placeholder:text-slate-500 focus:border-cyan-500 focus:outline-none"
          />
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

      {loading ? (
        <div className="flex items-center gap-2.5 rounded-2xl border border-slate-800 bg-slate-900/75 p-6 text-sm text-slate-300">
          <Loader2 className="h-4 w-4 animate-spin text-cyan-400" />
          <span>Compiling authorized risk dossiers...</span>
        </div>
      ) : episodes.length === 0 ? (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/75 p-6 text-sm text-slate-400">
          No risk dossiers match the active workspace or ticket filter.
        </div>
      ) : (
        <div className="space-y-6">
          {episodes.map((ep) => {
            const s = ep.summary ?? {};
            const requirements =
              s.intended_requirements ?? s.requirements ?? [];
            const commitments =
              s.explicit_commitments ?? s.commitments ?? [];
            const blockers = s.reported_blockers ?? [];
            const dependencies = s.dependencies ?? [];
            const conflicts = s.conflicts ?? [];
            const risks = s.inferred_risks ?? [];
            const actions = s.proposed_actions ?? s.proposed_human_actions ?? [];
            const timeline = s.historical_changes ?? s.timeline ?? [];

            return (
              <article
                key={ep.episode_id}
                className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/75 p-6"
              >
                <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-800 pb-4">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <div className="rounded-lg bg-cyan-500/10 p-1.5 text-cyan-400">
                        <GitBranch className="h-4 w-4" />
                      </div>
                      <span className="rounded-md bg-slate-800 px-2 py-0.5 font-mono text-sm font-bold text-cyan-300">
                        {ep.issue_key}
                      </span>
                      <span className="rounded-full border border-slate-700 bg-slate-800 px-2.5 py-0.5 text-[11px] font-medium text-slate-200">
                        Tracker: {s.recorded_state?.status ?? ep.status}
                      </span>
                      <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-medium text-emerald-300">
                        {ep.verification_state}
                      </span>
                    </div>
                    <h2 className="mt-2 font-display text-lg font-semibold text-white">
                      {ep.title}
                    </h2>
                  </div>

                  <div className="rounded-xl border border-slate-800 bg-slate-950/70 px-4 py-2.5 text-right text-xs text-slate-400">
                    <div>
                      Lead Owner:{" "}
                      <span className="font-semibold text-slate-100">
                        {s.recorded_state?.assignee ?? ep.owner}
                      </span>
                    </div>
                    <div className="mt-0.5">
                      Target Date:{" "}
                      <span className="font-mono text-slate-200">
                        {formatTimestamp(ep.due_date)}
                      </span>
                    </div>
                  </div>
                </div>

                <div className="grid gap-4 lg:grid-cols-2">
                  <div className="space-y-3.5 rounded-xl border border-slate-800 bg-slate-950/65 p-5">
                    <h3 className="text-xs font-semibold tracking-wider text-cyan-300 uppercase">
                      Corroborated Signals
                    </h3>

                    {requirements.length > 0 && (
                      <div>
                        <p className="text-[11px] font-semibold text-slate-400">
                          Acceptance Scope
                        </p>
                        <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-slate-200">
                          {requirements.map((r, i) => (
                            <li key={i}>{itemText(r)}</li>
                          ))}
                        </ul>
                      </div>
                    )}

                    {commitments.length > 0 && (
                      <div>
                        <p className="text-[11px] font-semibold text-slate-400">
                          Owner Pledges
                        </p>
                        <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-slate-200">
                          {commitments.map((c, i) => (
                            <li key={i}>{itemText(c)}</li>
                          ))}
                        </ul>
                      </div>
                    )}

                    {blockers.length > 0 && (
                      <div className="rounded-lg border border-rose-500/25 bg-rose-500/10 p-3">
                        <p className="text-[11px] font-semibold text-rose-300">
                          Active Impediments
                        </p>
                        <ul className="mt-1 list-disc space-y-1 pl-4 text-xs text-rose-100">
                          {blockers.map((b, i) => (
                            <li key={i}>{itemText(b)}</li>
                          ))}
                        </ul>
                      </div>
                    )}

                    {dependencies.length > 0 && (
                      <div>
                        <p className="text-[11px] font-semibold text-slate-400">
                          Upstream Dependencies
                        </p>
                        <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-slate-200">
                          {dependencies.map((d, i) => (
                            <li key={i}>{itemText(d)}</li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>

                  <div className="space-y-3.5 rounded-xl border border-amber-500/30 bg-amber-500/[0.06] p-5">
                    <h3 className="flex items-center gap-1.5 text-xs font-semibold tracking-wider text-amber-300 uppercase">
                      <AlertTriangle className="h-3.5 w-3.5 text-amber-400" />
                      Projected Bottlenecks &amp; Operator Steps
                    </h3>

                    {conflicts.length > 0 && (
                      <div className="space-y-1 rounded-lg border border-amber-500/30 bg-slate-950/80 p-3 text-xs text-amber-200">
                        <p className="font-semibold text-amber-300">
                          Contradictions Detected
                        </p>
                        {conflicts.map((cf, i) => (
                          <p key={i}>{itemText(cf)}</p>
                        ))}
                      </div>
                    )}

                    {risks.length > 0 && (
                      <div>
                        <p className="text-[11px] font-semibold text-amber-200">
                          Delivery Risk Signals
                        </p>
                        <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-slate-200">
                          {risks.map((r, i) => (
                            <li key={i}>{r}</li>
                          ))}
                        </ul>
                      </div>
                    )}

                    {actions.length > 0 && (
                      <div>
                        <p className="text-[11px] font-semibold text-emerald-300">
                          Advisory Next Steps (Read-Only)
                        </p>
                        <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-slate-200">
                          {actions.map((a, i) => (
                            <li key={i}>{a}</li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                </div>

                {timeline.length > 0 && (
                  <div className="border-t border-slate-800 pt-4">
                    <p className="mb-3 text-[11px] font-semibold tracking-wider text-slate-400 uppercase">
                      Chronological Change Log
                    </p>
                    <ul className="space-y-2 border-l border-slate-800 pl-4 text-xs text-slate-300">
                      {timeline.map((ev, i) => (
                        <li key={i} className="relative flex flex-wrap items-center gap-2">
                          <span className="absolute -left-[21px] h-2 w-2 rounded-full bg-cyan-400" />
                          {typeof ev === "object" && ev.time && (
                            <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[11px] text-cyan-300">
                              {formatTimestamp(ev.time)}
                            </span>
                          )}
                          <span>{itemText(ev)}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {ep.evidence.length > 0 && (
                  <div className="border-t border-slate-800 pt-4">
                    <p className="mb-2.5 text-[11px] font-semibold tracking-wider text-slate-400 uppercase">
                      Linked Source Artifacts ({ep.evidence.length})
                    </p>
                    <div className="flex flex-wrap gap-2">
                      {ep.evidence.map((ev, idx) => (
                        <button
                          key={`${ev.record_id}-${ev.role}-${idx}`}
                          type="button"
                          onClick={() => onOpenEvidence(ev.record_id)}
                          className="inline-flex items-center gap-2 rounded-xl border border-slate-800 bg-slate-950/70 px-3 py-2 text-xs transition hover:border-cyan-500/40 hover:bg-slate-900"
                        >
                          <SourceBadge sourceType={ev.source_type} />
                          <span className="max-w-[200px] truncate text-slate-200">
                            {ev.title ?? `${ev.role} artifact`}
                          </span>
                          <ExternalLink className="h-3 w-3 text-slate-500" />
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                <div className="flex items-center gap-1.5 text-[11px] text-slate-500">
                  <ShieldAlert className="h-3.5 w-3.5" />
                  <span>
                    Non-mutating synthesis · Refreshed {formatTimestamp(ep.recomputed_at)}
                  </span>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
