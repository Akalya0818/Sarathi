import { useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  Check,
  CheckCircle2,
  Copy,
  Loader2,
  SearchCode,
  Send,
  ShieldAlert,
  Sparkles,
  Square,
  Zap,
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
import { getSourceTheme, SourceBadge } from "../components/SourceBadge";

const SUGGESTED_QUESTIONS: Array<{
  tag: string;
  label: string;
  question: string;
  sources: SourceType[];
}> = [
  {
    tag: "CROSS-SOURCE",
    label: "PAY-104 Friday release risk",
    question:
      "Why is PAY-104's Friday release at risk even though Jira says In Progress?",
    sources: [],
  },
  {
    tag: "GITHUB",
    label: "QA acceptance conditions",
    question: "What are the QA acceptance conditions in the release policy?",
    sources: ["github"],
  },
  {
    tag: "TEAMS",
    label: "Aarav commitment & Priya blocker",
    question: "What did Aarav commit to in Teams and what blocker did Priya report?",
    sources: ["teams"],
  },
  {
    tag: "JIRA",
    label: "PAY-104 assignee & status changes",
    question: "What changed in PAY-104 assignee and status?",
    sources: ["jira"],
  },
  {
    tag: "EXACT SQL",
    label: "PAY-104 current status (no LLM)",
    question: "What is the current status of PAY-104?",
    sources: ["jira"],
  },
  {
    tag: "ABSTENTION",
    label: "Who approved production release?",
    question: "Who approved the production release for PAY-104?",
    sources: [],
  },
  {
    tag: "ARCHITECTURE",
    label: "How Sarathi's RAG pipeline works",
    question: "What is RAG and how does Sarathi's RAG pipeline work?",
    sources: ["github"],
  },
];

const PIPELINE_STAGES: Array<{ id: string; label: string }> = [
  { id: "routing", label: "Routing" },
  { id: "retrieving", label: "Retrieving" },
  { id: "reranking", label: "Reranking" },
  { id: "generating", label: "Generating" },
  { id: "validating", label: "Validating" },
  { id: "completed", label: "Completed" },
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
    "Why is PAY-104's Friday release at risk even though Jira says In Progress?"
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
        ? ["Limitations:", ...lastResult.limitations.map((l) => `- ${l}`)]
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
    <div className="mx-auto max-w-5xl space-y-6">
      {/* Centered Command Hero */}
      <div className="text-center space-y-2">
        <div className="inline-flex items-center gap-1.5 rounded-full border border-cyan-400/25 bg-cyan-500/10 px-3 py-1 font-mono text-[10px] font-semibold uppercase tracking-[0.18em] text-cyan-300">
          <Sparkles className="h-3 w-3" />
          Cross-Source Reasoning Console
        </div>
        <h1 className="font-display text-3xl font-bold tracking-tight text-white sm:text-4xl">
          Ask Sarathi
        </h1>
        <p className="text-sm text-slate-400">
          Query{" "}
          <span className="text-violet-300">
            {overview ? `${overview.source_counts.github} GitHub docs` : "GitHub"}
          </span>
          ,{" "}
          <span className="text-cyan-300">
            {overview ? `${overview.source_counts.teams_conversations} Teams threads` : "Teams"}
          </span>
          , and{" "}
          <span className="text-amber-300">
            {overview ? `${overview.source_counts.jira} Jira issues` : "Jira"}
          </span>{" "}
          with citation verification.
        </p>
      </div>

      {/* Prominent Glowing Prompt Composer */}
      <form
        onSubmit={(e) => void handleSubmit(e)}
        className="glass-panel rounded-3xl p-4 shadow-[0_0_48px_-18px_rgba(34,211,238,0.3)] sm:p-5 space-y-3"
      >
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
          <label htmlFor="ask-question-input" className="sr-only">
            Ask Sarathi a question
          </label>
          <input
            id="ask-question-input"
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask about a commitment, blocker, deployment, or release risk..."
            maxLength={500}
            className="min-w-0 flex-1 rounded-2xl border border-slate-700/80 bg-[#060911] px-4 py-3 text-sm text-white placeholder:text-slate-500 focus:border-cyan-400 focus:outline-none focus:ring-2 focus:ring-cyan-400/20"
          />
          {running ? (
            <button
              type="button"
              onClick={handleCancel}
              className="inline-flex shrink-0 items-center justify-center gap-2 rounded-2xl border border-rose-400/40 bg-rose-500/15 px-5 py-3 text-xs font-semibold text-rose-200 hover:bg-rose-500/25"
            >
              <Square className="h-3.5 w-3.5" />
              Cancel
            </button>
          ) : (
            <button
              type="submit"
              disabled={!question.trim()}
              aria-label="Submit question"
              className="inline-flex shrink-0 items-center justify-center gap-2 rounded-2xl bg-gradient-to-r from-cyan-400 to-indigo-500 px-6 py-3 text-xs font-bold text-slate-950 shadow-[0_0_24px_-6px_rgba(34,211,238,0.65)] transition-transform hover:scale-[1.02] disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-cyan-300"
            >
              <Send className="h-3.5 w-3.5" />
              Execute Query
            </button>
          )}
        </div>

        {/* Source filter chip bar */}
        <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-[10px] uppercase tracking-wider text-slate-500">
              Scope:
            </span>
            {(["github", "teams", "jira"] as SourceType[]).map((src) => {
              const active = selectedSources.includes(src);
              const theme = getSourceTheme(src);
              return (
                <button
                  key={src}
                  type="button"
                  onClick={() => toggleSource(src)}
                  aria-pressed={active}
                  className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium capitalize transition-all ${
                    active
                      ? `${theme.badge} ${theme.glow}`
                      : "border-slate-700/80 bg-slate-900/70 text-slate-400 hover:border-slate-600 hover:text-slate-200"
                  }`}
                >
                  <span className={`h-1.5 w-1.5 rounded-full ${active ? theme.dot : "bg-slate-600"}`} />
                  {src}
                </button>
              );
            })}
          </div>
          {lastResult?.timings_ms?.total_ms !== undefined && (
            <span className="inline-flex items-center gap-1 font-mono text-[11px] text-cyan-300">
              <Zap className="h-3 w-3" />
              {(lastResult.timings_ms.total_ms / 1000).toFixed(2)} s
            </span>
          )}
        </div>
      </form>

      {/* Horizontal Live Pipeline Stepper */}
      <div className="glass-panel overflow-x-auto rounded-2xl px-4 py-3">
        <ol
          aria-label="Backend query pipeline stages"
          className="flex min-w-[540px] items-center justify-between gap-2"
        >
          {PIPELINE_STAGES.map((st, idx) => {
            const hasStarted = Boolean(activeStage);
            const isDone =
              hasStarted &&
              (!running || idx < currentStageIdx || activeStage === "completed");
            const isActive = running && idx === currentStageIdx;

            return (
              <li key={st.id} className="flex flex-1 items-center gap-2">
                <div className="flex items-center gap-2 whitespace-nowrap">
                  {isActive ? (
                    <Loader2 className="h-4 w-4 animate-spin text-cyan-400" />
                  ) : isDone ? (
                    <CheckCircle2 className="h-4 w-4 text-teal-400" />
                  ) : (
                    <span className="h-2.5 w-2.5 rounded-full border border-slate-600 bg-slate-900" />
                  )}
                  <span
                    className={`font-mono text-[11px] font-medium ${
                      isActive
                        ? "text-cyan-200"
                        : isDone
                        ? "text-slate-100"
                        : "text-slate-500"
                    }`}
                  >
                    {st.label}
                  </span>
                </div>
                {idx < PIPELINE_STAGES.length - 1 && (
                  <div
                    className={`h-px flex-1 ${
                      isDone ? "bg-gradient-to-r from-teal-400/70 to-cyan-400/40" : "bg-slate-800"
                    }`}
                  />
                )}
              </li>
            );
          })}
        </ol>
      </div>

      {/* Prompt Pills Carousel */}
      <div className="flex gap-2.5 overflow-x-auto pb-1">
        {SUGGESTED_QUESTIONS.map((sq) => (
          <button
            key={sq.label}
            type="button"
            onClick={() => {
              setQuestion(sq.question);
              setSelectedSources(sq.sources);
            }}
            className="glass-panel glass-panel-hover shrink-0 rounded-2xl px-3.5 py-2.5 text-left"
          >
            <div className="font-mono text-[9px] font-semibold tracking-[0.16em] text-cyan-400">
              {sq.tag}
            </div>
            <div className="mt-0.5 text-xs font-medium text-slate-200">
              {sq.label}
            </div>
          </button>
        ))}
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-2xl border border-rose-500/35 bg-rose-500/12 p-4 text-sm text-rose-200"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
          <div>
            <p className="font-semibold">Request failed</p>
            <p className="mt-0.5 text-xs text-rose-200/85">{error}</p>
          </div>
        </div>
      )}

      {/* Grounded Answer Thread */}
      {lastResult && !running && (
        <div className="glass-panel rounded-3xl p-6 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800/80 pb-4">
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`rounded-full border px-3 py-1 font-mono text-[11px] font-semibold uppercase ${
                  lastResult.status === "answered"
                    ? "border-teal-400/35 bg-teal-500/12 text-teal-200"
                    : lastResult.status === "insufficient_evidence"
                    ? "border-amber-400/35 bg-amber-500/12 text-amber-200"
                    : "border-rose-400/35 bg-rose-500/12 text-rose-200"
                }`}
              >
                {lastResult.status.replace(/_/g, " ")}
              </span>
              {lastResult.route === "exact_jira_lookup" && (
                <span className="rounded-full border border-indigo-400/30 bg-indigo-500/12 px-3 py-1 font-mono text-[11px] text-indigo-200">
                  EXACT SQL · LLM BYPASSED
                </span>
              )}
              {lastResult.generation?.model &&
                lastResult.route !== "exact_jira_lookup" && (
                  <span className="font-mono text-[11px] text-slate-400">
                    {lastResult.generation.provider}:{lastResult.generation.model}
                  </span>
                )}
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => void handleCopy()}
                className="inline-flex items-center gap-1.5 rounded-full border border-slate-700 bg-slate-900/90 px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-cyan-400/50"
              >
                {copied ? (
                  <>
                    <Check className="h-3.5 w-3.5 text-teal-400" />
                    Copied
                  </>
                ) : (
                  <>
                    <Copy className="h-3.5 w-3.5" />
                    Copy
                  </>
                )}
              </button>
              <button
                type="button"
                onClick={onOpenInspector}
                className="inline-flex items-center gap-1.5 rounded-full border border-cyan-400/35 bg-cyan-500/12 px-3 py-1.5 text-xs font-medium text-cyan-200 hover:bg-cyan-500/20"
              >
                <SearchCode className="h-3.5 w-3.5" />
                Retrieval Inspector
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
              className="flex items-start gap-2.5 rounded-2xl border border-amber-400/35 bg-amber-500/12 p-4 text-xs text-amber-100"
            >
              <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
              <div>
                <p className="font-semibold uppercase tracking-wide">
                  {lastResult.status.replace(/_/g, " ")}
                </p>
                {lastResult.limitations.map((lim, i) => (
                  <p key={i} className="mt-1 text-amber-100/90">
                    {lim}
                  </p>
                ))}
              </div>
            </div>
          )}

          {/* Color-coded left-accent claim rails */}
          {[
            {
              title: "Recorded Facts",
              items: facts,
              rail: "border-l-teal-400 bg-teal-500/[0.06]",
              heading: "text-teal-300",
            },
            {
              title: "Reported Statements",
              items: reported,
              rail: "border-l-cyan-400 bg-cyan-500/[0.06]",
              heading: "text-cyan-300",
            },
            {
              title: "Inferred Delivery Risks",
              items: inferences,
              rail: "border-l-amber-400 bg-amber-500/[0.06]",
              heading: "text-amber-300",
            },
          ].map(
            (group) =>
              group.items.length > 0 && (
                <div key={group.title} className="space-y-2.5">
                  <h3
                    className={`font-mono text-[10px] font-semibold uppercase tracking-[0.18em] ${group.heading}`}
                  >
                    {group.title}
                  </h3>
                  <ul className="space-y-2">
                    {group.items.map((claim, idx) => (
                      <li
                        key={idx}
                        className={`rounded-xl border border-slate-800/80 border-l-2 px-4 py-3 text-sm leading-relaxed text-slate-100 ${group.rail}`}
                      >
                        <span>{claim.text}</span>
                        {claim.evidence_ids.length > 0 && (
                          <span className="ml-2 inline-flex flex-wrap gap-1 align-middle">
                            {claim.evidence_ids.map((eid) => {
                              const cit = citationById.get(eid);
                              if (!cit) return null;
                              return (
                                <button
                                  key={eid}
                                  type="button"
                                  onClick={() => onOpenEvidence(cit.record_id)}
                                  className="rounded-md border border-cyan-400/35 bg-cyan-500/15 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-cyan-200 transition-colors hover:bg-cyan-500/25 focus:outline-none focus:ring-2 focus:ring-cyan-400"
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
            <div className="space-y-2 rounded-2xl border border-violet-400/20 bg-violet-500/[0.06] p-4">
              <h3 className="font-mono text-[10px] font-semibold uppercase tracking-[0.18em] text-violet-300">
                Proposed Human Actions (Advisory Only)
              </h3>
              <ul className="list-disc space-y-1 pl-5 text-xs text-slate-200">
                {actions.map((act, idx) => (
                  <li key={idx}>{act}</li>
                ))}
              </ul>
            </div>
          )}

          {lastResult.limitations.length > 0 &&
            (lastResult.status === "answered" ||
              lastResult.status === "insufficient_evidence") && (
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 px-4 py-3 text-xs text-slate-300">
                <span className="font-semibold text-slate-100">Limitations: </span>
                {lastResult.limitations.join(" ")}
              </div>
            )}

          {lastResult.citations.length > 0 && (
            <div className="space-y-2.5 border-t border-slate-800/80 pt-4">
              <h3 className="font-mono text-[10px] font-semibold uppercase tracking-[0.18em] text-slate-400">
                {lastResult.citations.length} Source Citations · Click to inspect
              </h3>
              <div className="flex flex-wrap gap-2">
                {lastResult.citations.map((cit) => (
                  <button
                    key={cit.id}
                    type="button"
                    onClick={() => onOpenEvidence(cit.record_id)}
                    className="inline-flex items-center gap-2 rounded-xl border border-slate-800 bg-slate-950/75 px-3 py-2 text-left text-xs transition-all hover:border-cyan-400/40 hover:bg-slate-900 focus:outline-none focus:ring-2 focus:ring-cyan-400"
                  >
                    <span className="font-mono font-bold text-cyan-300">{cit.id}</span>
                    <SourceBadge sourceType={cit.source_type} />
                    <span className="max-w-[200px] truncate text-slate-200">
                      {cit.title}
                    </span>
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-800/80 pt-3 font-mono text-[10px] text-slate-500">
            <span>Updated {formatTimestamp(lastResult.freshness?.as_of)}</span>
            <span>
              Total:{" "}
              {lastResult.timings_ms?.total_ms !== undefined
                ? `${(lastResult.timings_ms.total_ms / 1000).toFixed(2)} s`
                : "—"}
              {lastResult.timings_ms?.generation_ms !== undefined
                ? ` · LLM ${(lastResult.timings_ms.generation_ms / 1000).toFixed(2)} s`
                : ""}
            </span>
          </div>
        </div>
      )}
    </div>
  );
}
