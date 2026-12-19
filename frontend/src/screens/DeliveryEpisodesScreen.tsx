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
      setError(err instanceof Error ? err.message : "Failed to load episodes");
    } finally {
      setLoading(false);
    }
  }, [token, workspaceId, issueFilter, onAuthExpired]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="font-mono text-[10px] font-semibold uppercase tracking-[0.2em] text-amber-400">
            Executive Risk Briefings
          </p>
          <h1 className="font-display mt-1 text-3xl font-bold tracking-tight text-white">
            Delivery Episodes
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Deterministic issue-centric views separating recorded facts from inferred delivery risks.
          </p>
        </div>

        <div className="w-full sm:w-64">
          <label htmlFor="episode-issue-filter" className="sr-only">
            Filter by issue key
          </label>
          <input
            id="episode-issue-filter"
            type="text"
            value={issueFilter}
            onChange={(e) => setIssueFilter(e.target.value)}
            placeholder="Filter issue key (e.g. PAY-104)"
            className="w-full rounded-full border border-slate-700/80 bg-[#060911] px-4 py-2 font-mono text-xs text-slate-100 placeholder:text-slate-500 focus:border-amber-400 focus:outline-none focus:ring-2 focus:ring-amber-400/20"
          />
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
          <span>Loading authorized delivery episodes...</span>
        </div>
      ) : episodes.length === 0 ? (
        <div className="glass-panel rounded-2xl p-6 text-sm text-slate-400">
          No delivery episodes found for this workspace or filter.
        </div>
      ) : (
        <div className="space-y-6">
          {episodes.map((ep) => {
            const s = ep.summary ?? {};
            const requirements = s.intended_requirements ?? s.requirements ?? [];
            const commitments = s.explicit_commitments ?? s.commitments ?? [];
            const blockers = s.reported_blockers ?? [];
            const dependencies = s.dependencies ?? [];
            const conflicts = s.conflicts ?? [];
            const risks = s.inferred_risks ?? [];
            const actions = s.proposed_actions ?? s.proposed_human_actions ?? [];
            const timeline = s.historical_changes ?? s.timeline ?? [];
            const hasRisk = blockers.length > 0 || risks.length > 0 || conflicts.length > 0;

            return (
              <article
                key={ep.episode_id}
                className={`glass-panel overflow-hidden rounded-3xl border-l-4 ${
                  hasRisk ? "border-l-amber-400" : "border-l-teal-400"
                }`}
              >
                {/* Header */}
                <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-800/80 bg-slate-900/50 px-6 py-4">
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <GitBranch className="h-4 w-4 text-amber-300" />
                      <span className="font-mono text-sm font-bold text-amber-300">
                        {ep.issue_key}
                      </span>
                      <span className="rounded-full border border-slate-700 bg-slate-950/70 px-2.5 py-0.5 font-mono text-[10px] text-slate-200">
                        Jira: {s.recorded_state?.status ?? ep.status}
                      </span>
                      <span className="rounded-full border border-teal-400/30 bg-teal-500/12 px-2.5 py-0.5 font-mono text-[10px] text-teal-200">
                        {ep.verification_state}
                      </span>
                    </div>
                    <h2 className="font-display text-lg font-semibold text-white">
                      {ep.title}
                    </h2>
                  </div>

                  <div className="flex flex-col items-end gap-1 font-mono text-[11px] text-slate-400">
                    <div>
                      owner: <span className="text-slate-100">{s.recorded_state?.assignee ?? ep.owner}</span>
                    </div>
                    <div>due: <span className="text-slate-200">{formatTimestamp(ep.due_date)}</span></div>
                  </div>
                </div>

                <div className="space-y-5 p-6">
                  {/* Facts vs Risks Dual Deck */}
                  <div className="grid gap-4 lg:grid-cols-2">
                    <div className="space-y-3 rounded-2xl border border-teal-400/20 bg-teal-500/[0.04] p-4">
                      <h3 className="font-mono text-[10px] font-semibold uppercase tracking-[0.18em] text-teal-300">
                        Recorded Facts &amp; Signals
                      </h3>

                      {requirements.length > 0 && (
                        <div>
                          <p className="text-[11px] font-semibold text-slate-300">Requirements</p>
                          <ul className="mt-1 list-disc space-y-1 pl-4 text-xs text-slate-300">
                            {requirements.map((r, i) => (
                              <li key={i}>{itemText(r)}</li>
                            ))}
                          </ul>
                        </div>
                      )}

                      {commitments.length > 0 && (
                        <div>
                          <p className="text-[11px] font-semibold text-cyan-200">Commitments</p>
                          <ul className="mt-1 list-disc space-y-1 pl-4 text-xs text-slate-200">
                            {commitments.map((c, i) => (
                              <li key={i}>{itemText(c)}</li>
                            ))}
                          </ul>
                        </div>
                      )}

                      {blockers.length > 0 && (
                        <div>
                          <p className="text-[11px] font-semibold text-rose-300">Reported Blockers</p>
                          <ul className="mt-1 list-disc space-y-1 pl-4 text-xs text-rose-100">
                            {blockers.map((b, i) => (
                              <li key={i}>{itemText(b)}</li>
                            ))}
                          </ul>
                        </div>
                      )}

                      {dependencies.length > 0 && (
                        <div>
                          <p className="text-[11px] font-semibold text-slate-300">Dependencies</p>
                          <ul className="mt-1 list-disc space-y-1 pl-4 text-xs text-slate-300">
                            {dependencies.map((d, i) => (
                              <li key={i}>{itemText(d)}</li>
                            ))}
                          </ul>
                        </div>
                      )}

                      {Array.isArray((s as Record<string, unknown>).deployments) &&
                        ((s as Record<string, unknown>).deployments as unknown[]).length > 0 && (
                          <div>
                            <p className="text-[11px] font-semibold text-violet-200">
                              Deployments &amp; Delivery Activity
                            </p>
                            <ul className="mt-1 list-disc space-y-1 pl-4 text-xs text-slate-200">
                              {((s as Record<string, unknown>).deployments as Record<string, unknown>[]).map(
                                (d, i) => (
                                  <li key={i}>
                                    {String(d.environment ?? "env")}:{" "}
                                    <span className="font-mono font-semibold">
                                      {String(d.current_status ?? "Unverified")}
                                    </span>
                                    {d.sha ? ` (${String(d.sha).slice(0, 8)})` : ""}
                                  </li>
                                )
                              )}
                            </ul>
                          </div>
                        )}

                      {Array.isArray((s as Record<string, unknown>).client_feedback) &&
                        ((s as Record<string, unknown>).client_feedback as unknown[]).length > 0 && (
                          <div>
                            <p className="text-[11px] font-semibold text-amber-200">
                              Client Feedback
                            </p>
                            <ul className="mt-1 list-disc space-y-1 pl-4 text-xs text-slate-200">
                              {((s as Record<string, unknown>).client_feedback as Record<string, unknown>[]).map(
                                (c, i) => (
                                  <li key={i}>
                                    {String(c.author_name ?? "Client")} ({String(c.author_role ?? "commenter")}):{" "}
                                    {String(c.body_text ?? "")}
                                  </li>
                                )
                              )}
                            </ul>
                          </div>
                        )}

                      {Array.isArray((s as Record<string, unknown>).attachments) &&
                        ((s as Record<string, unknown>).attachments as unknown[]).length > 0 && (
                          <div>
                            <p className="text-[11px] font-semibold text-slate-300">
                              Extracted Attachments
                            </p>
                            <ul className="mt-1 list-disc space-y-1 pl-4 text-xs text-slate-300">
                              {((s as Record<string, unknown>).attachments as Record<string, unknown>[]).map(
                                (a, i) => (
                                  <li key={i}>
                                    <span className="font-mono">{String(a.filename ?? "attachment")}</span>{" "}
                                    ({String(a.extraction_method ?? "text")}, {String(a.page_count ?? 1)}p)
                                  </li>
                                )
                              )}
                            </ul>
                          </div>
                        )}
                    </div>

                    <div className="space-y-3 rounded-2xl border border-amber-400/25 bg-amber-500/[0.05] p-4">
                      <h3 className="flex items-center gap-1.5 font-mono text-[10px] font-semibold uppercase tracking-[0.18em] text-amber-300">
                        <AlertTriangle className="h-3.5 w-3.5" />
                        Inferred Risks &amp; Proposed Actions
                      </h3>

                      {conflicts.length > 0 && (
                        <div className="space-y-1 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-100">
                          <p className="font-semibold text-rose-300">Conflicting Evidence</p>
                          {conflicts.map((cf, i) => (
                            <p key={i}>{itemText(cf)}</p>
                          ))}
                        </div>
                      )}

                      {risks.length > 0 && (
                        <div>
                          <p className="text-[11px] font-semibold text-amber-200">
                            Inferred Delivery Risks
                          </p>
                          <ul className="mt-1 list-disc space-y-1 pl-4 text-xs text-slate-200">
                            {risks.map((r, i) => (
                              <li key={i}>{r}</li>
                            ))}
                          </ul>
                        </div>
                      )}

                      {actions.length > 0 && (
                        <div>
                          <p className="text-[11px] font-semibold text-violet-300">
                            Proposed Human Actions (No Auto-Writeback)
                          </p>
                          <ul className="mt-1 list-disc space-y-1 pl-4 text-xs text-slate-200">
                            {actions.map((a, i) => (
                              <li key={i}>{a}</li>
                            ))}
                          </ul>
                        </div>
                      )}
                    </div>
                  </div>

                  {/* Vertical Connected Timeline */}
                  {timeline.length > 0 && (
                    <div className="border-t border-slate-800/80 pt-4">
                      <p className="mb-3 font-mono text-[10px] font-semibold uppercase tracking-[0.18em] text-slate-400">
                        Historical Timeline
                      </p>
                      <ol className="relative ml-2 space-y-3 border-l border-slate-700/80 pl-5">
                        {timeline.map((ev, i) => (
                          <li key={i} className="relative text-xs text-slate-200">
                            <span
                              aria-hidden="true"
                              className="absolute -left-[25px] top-1.5 h-2 w-2 rounded-full bg-cyan-400 shadow-[0_0_8px_#22d3ee]"
                            />
                            <div className="flex flex-wrap items-center gap-2">
                              {typeof ev === "object" && ev.time && (
                                <span className="rounded bg-slate-900 px-1.5 py-0.5 font-mono text-[10px] text-slate-400">
                                  {formatTimestamp(ev.time)}
                                </span>
                              )}
                              <span>{itemText(ev)}</span>
                            </div>
                          </li>
                        ))}
                      </ol>
                    </div>
                  )}

                  {/* Evidence chips */}
                  {ep.evidence.length > 0 && (
                    <div className="border-t border-slate-800/80 pt-4">
                      <p className="mb-2.5 font-mono text-[10px] font-semibold uppercase tracking-[0.18em] text-slate-400">
                        Supporting Evidence ({ep.evidence.length})
                      </p>
                      <div className="flex flex-wrap gap-2">
                        {ep.evidence.map((ev, idx) => (
                          <button
                            key={`${ev.record_id}-${ev.role}-${idx}`}
                            type="button"
                            onClick={() => onOpenEvidence(ev.record_id)}
                            className="inline-flex items-center gap-2 rounded-xl border border-slate-800 bg-slate-950/75 px-3 py-1.5 text-xs transition-colors hover:border-cyan-400/40 hover:bg-slate-900"
                          >
                            <SourceBadge sourceType={ev.source_type} />
                            <span className="max-w-[200px] truncate text-slate-200">
                              {ev.title ?? `${ev.role} evidence`}
                            </span>
                            <ExternalLink className="h-3 w-3 text-slate-500" />
                          </button>
                        ))}
                      </div>
                    </div>
                  )}

                  <div className="flex items-center gap-1.5 font-mono text-[10px] text-slate-500">
                    <ShieldAlert className="h-3 w-3" />
                    <span>
                      Read-only synthesis · Recomputed {formatTimestamp(ep.recomputed_at)}
                    </span>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
