import { useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  Check,
  CheckCircle2,
  Circle,
  Copy,
  Loader2,
  SearchCode,
  Send,
  ShieldAlert,
  Sparkles,
  Square,
} from "lucide-react";
import {
  ApiError,
  pollQuery,
  submitQuery,
  type OverviewOut,
  type QueryPollOut,
  type QueryResponseOut,
  type SourceType,
} from "../api/client";
import { formatTimestamp } from "../utils/sanitize";
import { SourceBadge } from "../components/SourceBadge";

const SUGGESTED_QUESTIONS: Array<{
  label: string;
  question: string;
  sources: SourceType[];
}> = [
  {
    label: "Launch Risk Audit · PAY-104",
    question:
      "Assess Friday's launch readiness for PAY-104 across repository policies, team chats, and Jira.",
    sources: [],
  },
  {
    label: "QA Gate Rules · GitHub",
    question:
      "Which quality assurance sign-off rules are mandatory under our release policy?",
    sources: ["github"],
  },
  {
    label: "Standup Signals · Teams",
    question:
      "Summarize Aarav's engineering commitments and Priya's reported blockers from team chat.",
    sources: ["teams"],
  },
  {
    label: "Ticket Transitions · Jira",
    question:
      "Detail the recent assignee and workflow state transitions recorded on PAY-104.",
    sources: ["jira"],
  },
  {
    label: "Direct Ticket Lookup · PAY-104",
    question: "What is the current status of PAY-104?",
    sources: ["jira"],
  },
  {
    label: "Sign-Off Verification · Abstention",
    question:
      "Which stakeholder formally signed off on shipping PAY-104 to production?",
    sources: [],
  },
  {
    label: "Pipeline Architecture · Docs",
    question:
      "Explain how this system combines vector search, lexical matching, and reranking.",
    sources: ["github"],
  },
];

const PIPELINE_STAGES: Array<{ id: string; label: string }> = [
  { id: "routing", label: "Route" },
  { id: "retrieving", label: "Retrieve" },
  { id: "reranking", label: "Rerank" },
  { id: "generating", label: "Synthesize" },
  { id: "validating", label: "Verify" },
  { id: "completed", label: "Done" },
];

function stageIndex(stage: string): number {
  const idx = PIPELINE_STAGES.findIndex((s) => s.id === stage);
  return idx >= 0 ? idx : 0;
}

interface AskSarathiScreenProps {
  token: string;
  workspaceId: string;
  overview: OverviewOut | null;
  lastResult: QueryResponseOut | null;
  onResult: (question: string, res: QueryResponseOut) => void;
  onOpenEvidence: (recordId: string) => void;
  onOpenInspector: () => void;
  onAuthExpired: () => void;
}

export function AskSarathiScreen({
  token,
  workspaceId,
  overview,
  lastResult,
  onResult,
  onOpenEvidence,
  onOpenInspector,
  onAuthExpired,
}: AskSarathiScreenProps) {
  const [question, setQuestion] = useState(
    "Assess Friday's launch readiness for PAY-104 across repository policies, team chats, and Jira."
  );
  const [selectedSources, setSelectedSources] = useState<SourceType[]>([]);
  const [activeStage, setActiveStage] = useState<string>(
    lastResult ? "completed" : ""
  );
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const runIdRef = useRef(0);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  const toggleSource = (src: SourceType) => {
    setSelectedSources((prev) =>
      prev.includes(src) ? prev.filter((s) => s !== src) : [...prev, src]
    );
  };

  const handleCancel = () => {
    runIdRef.current += 1;
    abortRef.current?.abort();
    setRunning(false);
    setActiveStage("");
  };

  const handleSubmit = async (e?: React.FormEvent) => {
    e?.preventDefault();
    const trimmed = question.trim();
    if (!trimmed) return;

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    const myRunId = ++runIdRef.current;

    setRunning(true);
    setError(null);
    setActiveStage("routing");

    try {
      const initial = await submitQuery(
        token,
        {
          workspace_id: workspaceId,
          question: trimmed,
          source_types: selectedSources.length > 0 ? selectedSources : null,
          include_debug: true,
          async_mode: true,
        },
        controller.signal
      );

      if (myRunId !== runIdRef.current) return;

      if ("completed" in initial) {
        let pollState: QueryPollOut = initial;
        setActiveStage(pollState.stage || "routing");

        while (!pollState.completed) {
          await new Promise<void>((resolve, reject) => {
            const t = window.setTimeout(resolve, 300);
            controller.signal.addEventListener(
              "abort",
              () => {
                window.clearTimeout(t);
                reject(new DOMException("Aborted", "AbortError"));
              },
              { once: true }
            );
          });
          if (myRunId !== runIdRef.current) return;
          pollState = await pollQuery(
            token,
            pollState.query_id,
            workspaceId,
            controller.signal
          );
          if (myRunId !== runIdRef.current) return;
          setActiveStage(pollState.stage || "completed");
        }

        if (pollState.result) {
          setActiveStage("completed");
          onResult(trimmed, pollState.result);
        }
      } else {
        setActiveStage("completed");
        onResult(trimmed, initial);
      }
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        return;
      }
      if (err instanceof ApiError && err.status === 401) {
        onAuthExpired();
      }
      setActiveStage("");
      setError(
        err instanceof Error ? err.message : "Query execution failed unexpectedly."
      );
    } finally {
      if (myRunId === runIdRef.current) {
        setRunning(false);
      }
    }
  };

  const handleCopy = async () => {
    if (!lastResult) return;
    const lines = [
      ...lastResult.claims.map((c) => `[${c.kind}] ${c.text} (${c.evidence_ids.join(", ")})`),
      ...(lastResult.limitations.length > 0
        ? ["Coverage Gaps:", ...lastResult.limitations.map((l) => `- ${l}`)]
        : []),
    ];
    await navigator.clipboard.writeText(lines.join("\n"));
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1800);
  };

  const facts = lastResult?.claims.filter((c) => c.kind === "fact") ?? [];
  const reported = lastResult?.claims.filter((c) => c.kind === "reported") ?? [];
  const inferences = lastResult?.claims.filter((c) => c.kind === "inference") ?? [];
  const actions = lastResult?.proposed_actions ?? [];
  const citationById = new Map(
    (lastResult?.citations ?? []).map((c) => [c.id, c])
  );

  const currentStageIdx = stageIndex(activeStage || (lastResult ? "completed" : ""));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold tracking-tight text-white">
            Signal Copilot
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Cross-examine release commitments, QA gates, and hidden blockers across connected feeds.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <div className="inline-flex items-center gap-2 rounded-full border border-sky-500/30 bg-sky-500/10 px-3 py-1 text-sky-200">
            <span className="h-1.5 w-1.5 rounded-full bg-sky-400" />
            <span className="font-semibold">GitHub</span>
            <span className="font-mono text-sky-300">
              {overview ? `${overview.source_counts.github} specs` : "Syncing..."}
            </span>
          </div>
          <div className="inline-flex items-center gap-2 rounded-full border border-indigo-500/30 bg-indigo-500/10 px-3 py-1 text-indigo-200">
            <span className="h-1.5 w-1.5 rounded-full bg-indigo-400" />
            <span className="font-semibold">Teams</span>
            <span className="font-mono text-indigo-300">
              {overview
                ? `${overview.source_counts.teams_conversations} threads · ${overview.source_counts.teams_messages} segments`
                : "Syncing..."}
            </span>
          </div>
          <div className="inline-flex items-center gap-2 rounded-full border border-amber-500/30 bg-amber-500/10 px-3 py-1 text-amber-200">
            <span className="h-1.5 w-1.5 rounded-full bg-amber-400" />
            <span className="font-semibold">Jira</span>
            <span className="font-mono text-amber-300">
              {overview ? `${overview.source_counts.jira} tickets` : "Syncing..."}
            </span>
          </div>
        </div>
      </div>

      {/* Horizontal Execution Trace Stepper */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/75 px-5 py-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-cyan-400" />
            <h2 className="text-xs font-semibold tracking-wider text-slate-300 uppercase">
              Execution Trace
            </h2>
          </div>

          <div className="flex flex-wrap items-center gap-4 text-xs text-slate-400">
            <div>
              Latency:{" "}
              <span className="font-mono font-semibold text-cyan-300">
                {lastResult?.timings_ms?.total_ms !== undefined
                  ? `${(lastResult.timings_ms.total_ms / 1000).toFixed(2)} s`
                  : "—"}
              </span>
            </div>
            {lastResult?.timings_ms?.generation_ms !== undefined && (
              <div>
                Model time:{" "}
                <span className="font-mono text-indigo-300">
                  {(lastResult.timings_ms.generation_ms / 1000).toFixed(2)} s
                </span>
              </div>
            )}
          </div>
        </div>

        <ol
          aria-label="Backend query pipeline stages"
          className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6"
        >
          {PIPELINE_STAGES.map((st, idx) => {
            const hasStarted = Boolean(activeStage);
            const isDone =
              hasStarted &&
              (!running || idx < currentStageIdx || activeStage === "completed");
            const isActive = running && idx === currentStageIdx;

            return (
              <li
                key={st.id}
                className={`flex items-center gap-2 rounded-xl border px-3 py-2 text-xs transition ${
                  isActive
                    ? "border-cyan-500/50 bg-cyan-500/15 text-white shadow-[0_0_15px_rgba(6,182,212,0.15)]"
                    : isDone
                    ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-200"
                    : "border-slate-800 bg-slate-950/50 text-slate-500"
                }`}
              >
                {isActive ? (
                  <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-cyan-400" />
                ) : isDone ? (
                  <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
                ) : (
                  <Circle className="h-3.5 w-3.5 shrink-0 text-slate-600" />
                )}
                <span className="font-medium">{st.label}</span>
              </li>
            );
          })}
        </ol>
      </section>

      <div className="grid gap-5 lg:grid-cols-12">
        <aside className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900/75 p-4 lg:col-span-4 lg:h-fit">
          <p className="text-[11px] font-semibold tracking-wider text-slate-400 uppercase">
            Prompt Templates
          </p>
          <div className="space-y-2">
            {SUGGESTED_QUESTIONS.map((sq) => {
              const selected = question === sq.question;
              return (
                <button
                  key={sq.label}
                  type="button"
                  onClick={() => {
                    setQuestion(sq.question);
                    setSelectedSources(sq.sources);
                  }}
                  className={`w-full rounded-xl border p-3 text-left transition focus:outline-none focus:ring-2 focus:ring-cyan-500 ${
                    selected
                      ? "border-cyan-500/40 bg-cyan-500/10 text-white"
                      : "border-slate-800 bg-slate-950/60 text-slate-300 hover:border-slate-700 hover:bg-slate-900 hover:text-white"
                  }`}
                >
                  <div className="text-xs font-semibold">{sq.label}</div>
                  <p className="mt-1 line-clamp-2 text-[11px] text-slate-400">
                    {sq.question}
                  </p>
                </button>
              );
            })}
          </div>
        </aside>

        <div className="space-y-4 lg:col-span-8">
          <form
            onSubmit={(e) => void handleSubmit(e)}
            className="space-y-3.5 rounded-2xl border border-slate-800 bg-slate-900/80 p-5 shadow-lg"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-medium text-slate-400">
                Restrict feeds (optional):
              </span>
              <div className="flex flex-wrap items-center gap-2">
                {(["github", "teams", "jira"] as SourceType[]).map((src) => {
                  const active = selectedSources.includes(src);
                  return (
                    <button
                      key={src}
                      type="button"
                      onClick={() => toggleSource(src)}
                      aria-pressed={active}
                      className={`rounded-lg border px-3 py-1 text-xs font-semibold capitalize transition ${
                        active
                          ? "border-cyan-400/50 bg-cyan-500/20 text-cyan-200 shadow-[0_0_12px_rgba(6,182,212,0.15)]"
                          : "border-slate-700 bg-slate-950/70 text-slate-400 hover:border-slate-600 hover:text-slate-200"
                      }`}
                    >
                      {src}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="flex flex-col gap-2.5 sm:flex-row">
              <label htmlFor="ask-question-input" className="sr-only">
                Query release intelligence
              </label>
              <input
                id="ask-question-input"
                type="text"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Query a release milestone, owner commitment, or QA dependency..."
                maxLength={500}
                className="min-w-0 flex-1 rounded-xl border border-slate-700 bg-slate-950/90 px-4 py-2.5 text-sm text-white placeholder:text-slate-500 focus:border-cyan-500 focus:outline-none focus:ring-2 focus:ring-cyan-500/25"
              />
              {running ? (
                <button
                  type="button"
                  onClick={handleCancel}
                  className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-rose-500/40 bg-rose-500/15 px-4 py-2.5 text-xs font-semibold text-rose-200 hover:bg-rose-500/25"
                >
                  <Square className="h-3.5 w-3.5" />
                  Abort
                </button>
              ) : (
                <button
                  type="submit"
                  disabled={!question.trim()}
                  aria-label="Submit question"
                  className="inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-cyan-500 to-indigo-500 px-5 py-2.5 text-xs font-bold text-slate-950 shadow-[0_0_20px_rgba(6,182,212,0.25)] transition hover:brightness-110 disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-cyan-400"
                >
                  <Send className="h-3.5 w-3.5" />
                  Run Query
                </button>
              )}
            </div>
          </form>

          {error && (
            <div
              role="alert"
              className="flex items-start gap-2.5 rounded-2xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-200"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
              <div>
                <p className="font-medium text-rose-100">Query failed</p>
                <p className="mt-0.5 text-xs text-rose-200/90">{error}</p>
              </div>
            </div>
          )}

          {lastResult && !running && (
            <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/80 p-6">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-4">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`rounded-full border px-3 py-0.5 text-xs font-semibold ${
                      lastResult.status === "answered"
                        ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                        : lastResult.status === "insufficient_evidence"
                        ? "border-amber-500/30 bg-amber-500/10 text-amber-300"
                        : "border-rose-500/30 bg-rose-500/10 text-rose-300"
                    }`}
                  >
                    {lastResult.status.replace(/_/g, " ")}
                  </span>
                  {lastResult.route === "exact_jira_lookup" && (
                    <span className="rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-0.5 text-xs font-medium text-cyan-200">
                      Direct SQL Route (No LLM)
                    </span>
                  )}
                  {lastResult.generation?.model &&
                    lastResult.route !== "exact_jira_lookup" && (
                      <span className="rounded-md bg-slate-950 px-2 py-0.5 font-mono text-xs text-slate-400">
                        {lastResult.generation.provider}:{lastResult.generation.model}
                      </span>
                    )}
                </div>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => void handleCopy()}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/80 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-slate-600 hover:bg-slate-800"
                  >
                    {copied ? (
                      <>
                        <Check className="h-3.5 w-3.5 text-emerald-400" />
                        Copied
                      </>
                    ) : (
                      <>
                        <Copy className="h-3.5 w-3.5" />
                        Copy Brief
                      </>
                    )}
                  </button>
                  <button
                    type="button"
                    onClick={onOpenInspector}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-500/30 bg-cyan-500/10 px-3 py-1.5 text-xs font-semibold text-cyan-200 transition hover:bg-cyan-500/20"
                  >
                    <SearchCode className="h-3.5 w-3.5" />
                    Open Ranking Trace
                  </button>
                </div>
              </div>

              {(lastResult.status === "blocked_provenance" ||
                lastResult.status === "evidence_changed" ||
                lastResult.status === "quota_exhausted" ||
                lastResult.status === "provider_unavailable" ||
                lastResult.status === "generation_failed") && (
                <div
                  role="alert"
                  className="flex items-start gap-2.5 rounded-xl border border-amber-500/30 bg-amber-500/10 p-3.5 text-xs text-amber-200"
                >
                  <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
                  <div>
                    <p className="font-semibold text-amber-100">
                      {lastResult.status.replace(/_/g, " ")}
                    </p>
                    {lastResult.limitations.map((lim, i) => (
                      <p key={i} className="mt-1">
                        {lim}
                      </p>
                    ))}
                  </div>
                </div>
              )}

              {[
                {
                  title: "Verified Ledger",
                  items: facts,
                  accent: "border-l-cyan-400",
                },
                {
                  title: "Team Communications",
                  items: reported,
                  accent: "border-l-indigo-400",
                },
                {
                  title: "Projected Bottlenecks",
                  items: inferences,
                  accent: "border-l-amber-400",
                },
              ].map(
                (group) =>
                  group.items.length > 0 && (
                    <div key={group.title} className="space-y-2.5">
                      <h3 className="text-[11px] font-semibold tracking-wider text-slate-400 uppercase">
                        {group.title}
                      </h3>
                      <ul className="space-y-2">
                        {group.items.map((claim, idx) => (
                          <li
                            key={idx}
                            className={`rounded-xl border border-slate-800 border-l-4 ${group.accent} bg-slate-950/70 px-4 py-3 text-sm text-slate-200`}
                          >
                            <span>{claim.text}</span>
                            {claim.evidence_ids.length > 0 && (
                              <span className="ml-2 inline-flex flex-wrap gap-1.5 align-middle">
                                {claim.evidence_ids.map((eid) => {
                                  const cit = citationById.get(eid);
                                  if (!cit) return null;
                                  return (
                                    <button
                                      key={eid}
                                      type="button"
                                      onClick={() => onOpenEvidence(cit.record_id)}
                                      className="inline-flex items-center rounded-md border border-cyan-500/35 bg-cyan-500/15 px-2 py-0.5 font-mono text-[11px] font-semibold text-cyan-200 transition hover:bg-cyan-500/30 focus:outline-none focus:ring-2 focus:ring-cyan-400"
                                    >
                                      {eid}
                                    </button>
                                  );
                                })}
                              </span>
                            )}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )
              )}

              {actions.length > 0 && (
                <div className="space-y-2 rounded-xl border border-emerald-500/20 bg-emerald-500/5 p-4">
                  <h3 className="text-[11px] font-semibold tracking-wider text-emerald-300 uppercase">
                    Recommended Operator Steps (Read-Only)
                  </h3>
                  <ul className="list-disc space-y-1.5 pl-5 text-xs text-slate-200">
                    {actions.map((act, idx) => (
                      <li key={idx}>{act}</li>
                    ))}
                  </ul>
                </div>
              )}

              {lastResult.limitations.length > 0 &&
                (lastResult.status === "answered" ||
                  lastResult.status === "insufficient_evidence") && (
                  <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 text-xs text-slate-300">
                    <span className="font-semibold text-slate-100">Coverage Gaps: </span>
                    {lastResult.limitations.join(" ")}
                  </div>
                )}

              {lastResult.citations.length > 0 && (
                <div className="space-y-3 border-t border-slate-800 pt-4">
                  <h3 className="text-[11px] font-semibold tracking-wider text-slate-400 uppercase">
                    {lastResult.citations.length} Verified Artifacts · Select to inspect
                  </h3>
                  <div className="grid gap-2.5 sm:grid-cols-2">
                    {lastResult.citations.map((cit) => (
                      <button
                        key={cit.id}
                        type="button"
                        onClick={() => onOpenEvidence(cit.record_id)}
                        className="flex items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-950/70 px-3 py-2.5 text-left text-xs transition hover:border-cyan-500/40 hover:bg-slate-900 focus:outline-none focus:ring-2 focus:ring-cyan-500"
                      >
                        <div className="flex min-w-0 items-center gap-2">
                          <span className="font-mono font-bold text-cyan-300">
                            {cit.id}
                          </span>
                          <SourceBadge sourceType={cit.source_type} />
                          <span className="truncate text-slate-200">
                            {cit.title}
                          </span>
                        </div>
                      </button>
                    ))}
                  </div>
                </div>
              )}

              <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-800 pt-3 text-[11px] text-slate-400">
                <span>
                  Snapshot {formatTimestamp(lastResult.freshness?.as_of)}
                </span>
                <span className="font-mono">
                  Total duration:{" "}
                  {lastResult.timings_ms?.total_ms !== undefined
                    ? `${(lastResult.timings_ms.total_ms / 1000).toFixed(2)} s`
                    : "—"}
                </span>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
