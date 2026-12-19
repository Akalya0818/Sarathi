import { useEffect, useRef, useState } from "react";
import {
  ExternalLink,
  Hash,
  Link2,
  Loader2,
  ShieldAlert,
  User,
  X,
} from "lucide-react";
import { ApiError, fetchEvidence, type EvidenceOut } from "../api/client";
import { formatTimestamp, sanitizeExternalUrl } from "../utils/sanitize";
import { SourceBadge } from "./SourceBadge";

interface EvidenceDrawerProps {
  recordId: string | null;
  workspaceId: string;
  token: string | null;
  onClose: () => void;
  onAuthExpired?: () => void;
}

export function EvidenceDrawer({
  recordId,
  workspaceId,
  token,
  onClose,
  onAuthExpired,
}: EvidenceDrawerProps) {
  const [evidence, setEvidence] = useState<EvidenceOut | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const closeBtnRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    if (!recordId) {
      setEvidence(null);
      setError(null);
      return;
    }
    closeBtnRef.current?.focus();
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [recordId, onClose]);

  useEffect(() => {
    if (!recordId || !token || !workspaceId) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    setEvidence(null);

    fetchEvidence(token, recordId, workspaceId)
      .then((res) => {
        if (!cancelled) setEvidence(res);
      })
      .catch((err) => {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 401) {
          onAuthExpired?.();
        }
        setError(
          err instanceof Error
            ? err.message
            : "Unable to verify and load authorized evidence."
        );
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [recordId, workspaceId, token, onAuthExpired]);

  if (!recordId) return null;

  const safeUrl = sanitizeExternalUrl(evidence?.origin_url);
  const loc = evidence?.source_locator ?? {};

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-black/65 backdrop-blur-sm"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <aside
        role="dialog"
        aria-modal="true"
        aria-label="Evidence details"
        className="flex h-full w-full max-w-2xl flex-col border-l border-cyan-400/20 bg-[#0b101d]/95 text-slate-100 shadow-[-24px_0_64px_-20px_rgba(0,0,0,0.9)] backdrop-blur-2xl"
      >
        <div className="flex items-center justify-between border-b border-slate-800/90 bg-slate-900/60 px-6 py-4">
          <div className="flex items-center gap-3">
            {evidence && <SourceBadge sourceType={evidence.source_type} />}
            <h2 className="font-display text-sm font-semibold tracking-wide text-white">
              Authorized Source Evidence
            </h2>
          </div>
          <button
            ref={closeBtnRef}
            type="button"
            onClick={onClose}
            aria-label="Close evidence drawer"
            className="rounded-lg border border-slate-700/80 bg-slate-900 p-1.5 text-slate-400 transition-colors hover:border-cyan-400/50 hover:text-cyan-200 focus:outline-none focus:ring-2 focus:ring-cyan-400"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto p-6">
          {loading && (
            <div
              role="status"
              className="flex items-center gap-2.5 rounded-2xl border border-slate-800 bg-slate-900/70 p-4 text-sm text-slate-300"
            >
              <Loader2 className="h-4 w-4 animate-spin text-cyan-400" />
              <span>Revalidating authorization and loading active revision...</span>
            </div>
          )}

          {error && (
            <div
              role="alert"
              className="flex items-start gap-2.5 rounded-2xl border border-rose-500/35 bg-rose-500/12 p-4 text-sm text-rose-200"
            >
              <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
              <div>
                <p className="font-semibold">Evidence unavailable</p>
                <p className="mt-1 text-xs text-rose-200/85">{error}</p>
              </div>
            </div>
          )}

          {evidence && (
            <>
              <div className="glass-panel space-y-4 rounded-2xl p-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono text-xs text-slate-400">
                    {evidence.project_key} <span className="text-slate-600">/</span>{" "}
                    <span className="text-cyan-300">{evidence.external_id}</span>
                  </span>
                  <span className="rounded-full border border-teal-400/30 bg-teal-500/10 px-2.5 py-0.5 font-mono text-[11px] font-medium text-teal-200">
                    rev.{evidence.revision_number}
                  </span>
                </div>

                <h3 className="font-display text-lg font-semibold leading-snug text-white">
                  {evidence.title}
                </h3>

                <dl className="grid grid-cols-1 gap-2.5 border-t border-slate-800/80 pt-3.5 text-xs sm:grid-cols-2">
                  <div className="flex items-center gap-2 text-slate-300">
                    <User className="h-3.5 w-3.5 text-slate-500" />
                    <dt className="text-slate-500">Author:</dt>
                    <dd className="font-medium text-slate-100">
                      {evidence.author ?? "Not recorded"}
                    </dd>
                  </div>
                  <div className="flex items-center gap-2 text-slate-300">
                    <Hash className="h-3.5 w-3.5 text-slate-500" />
                    <dt className="text-slate-500">Hash:</dt>
                    <dd className="font-mono text-cyan-200">
                      {evidence.content_hash.slice(0, 12)}
                    </dd>
                  </div>
                  <div className="text-slate-400">
                    <dt className="inline">Event: </dt>
                    <dd className="inline text-slate-200">
                      {formatTimestamp(evidence.event_time)}
                    </dd>
                  </div>
                  <div className="text-slate-400">
                    <dt className="inline">Ingested: </dt>
                    <dd className="inline text-slate-200">
                      {formatTimestamp(evidence.ingested_at)}
                    </dd>
                  </div>
                </dl>

                {Object.keys(loc).length > 0 && (
                  <div className="space-y-1.5 rounded-xl border border-slate-800 bg-slate-950/75 px-4 py-3 text-xs text-slate-300">
                    {typeof loc.repository === "string" && (
                      <div>
                        <span className="text-slate-500">Repository:</span>{" "}
                        <span className="font-mono text-violet-200">{loc.repository}</span>
                      </div>
                    )}
                    {typeof loc.path === "string" && (
                      <div>
                        <span className="text-slate-500">File path:</span>{" "}
                        <span className="font-mono text-slate-200">{loc.path}</span>
                      </div>
                    )}
                    {typeof loc.line_start === "number" && (
                      <div>
                        <span className="text-slate-500">Lines:</span>{" "}
                        <span className="font-mono text-slate-200">
                          {loc.line_start}
                          {typeof loc.line_end === "number" ? `–${loc.line_end}` : ""}
                        </span>
                      </div>
                    )}
                    {typeof loc.conversation_id === "string" && (
                      <div>
                        <span className="text-slate-500">Conversation ID:</span>{" "}
                        <span className="font-mono text-cyan-200">{loc.conversation_id}</span>
                      </div>
                    )}
                    {typeof loc.channel === "string" && (
                      <div>
                        <span className="text-slate-500">Channel:</span> {loc.channel}
                      </div>
                    )}
                    {typeof loc.issue_key === "string" && (
                      <div>
                        <span className="text-slate-500">Jira issue:</span>{" "}
                        <span className="font-mono text-amber-300">{loc.issue_key}</span>
                      </div>
                    )}
                    {typeof loc.sha === "string" && (
                      <div>
                        <span className="text-slate-500">Commit SHA:</span>{" "}
                        <span className="font-mono text-violet-200">{loc.sha.slice(0, 12)}</span>
                      </div>
                    )}
                    {typeof loc.pr_number === "number" && (
                      <div>
                        <span className="text-slate-500">Pull Request:</span> #{loc.pr_number}
                        {typeof loc.state === "string" ? ` (${loc.state})` : ""}
                      </div>
                    )}
                    {typeof loc.workflow_name === "string" && (
                      <div>
                        <span className="text-slate-500">Workflow:</span> {loc.workflow_name}
                        {typeof loc.conclusion === "string" ? ` · ${loc.conclusion}` : ""}
                      </div>
                    )}
                    {typeof loc.environment === "string" && (
                      <div>
                        <span className="text-slate-500">Deployment:</span> {loc.environment}
                        {typeof loc.current_status === "string"
                          ? ` · ${loc.current_status}`
                          : " · Unverified"}
                      </div>
                    )}
                    {typeof loc.author_role === "string" && (
                      <div>
                        <span className="text-slate-500">Verified Role:</span> {loc.author_role}
                      </div>
                    )}
                    {typeof loc.filename === "string" && (
                      <div>
                        <span className="text-slate-500">Attachment:</span>{" "}
                        <span className="font-mono text-amber-200">{loc.filename}</span>
                        {typeof loc.page_number === "number"
                          ? ` (Page ${loc.page_number})`
                          : ""}
                      </div>
                    )}
                    {typeof loc.extraction_method === "string" && (
                      <div>
                        <span className="text-slate-500">Extraction:</span>{" "}
                        <span className="font-mono text-cyan-200">{loc.extraction_method}</span>
                        {typeof loc.ocr_confidence === "number"
                          ? ` · OCR confidence ${loc.ocr_confidence}% (uncertainty ${typeof loc.ocr_uncertainty === "number" ? loc.ocr_uncertainty : (100 - loc.ocr_confidence).toFixed(1)}%)`
                          : ""}
                      </div>
                    )}
                  </div>
                )}

                <div className="pt-1">
                  {safeUrl ? (
                    <a
                      href={safeUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-400/30 bg-cyan-500/10 px-3 py-1.5 text-xs font-medium text-cyan-200 transition-colors hover:bg-cyan-500/20 focus:outline-none focus:ring-2 focus:ring-cyan-400"
                    >
                      <ExternalLink className="h-3.5 w-3.5" />
                      Open source reference
                    </a>
                  ) : (
                    <div className="inline-flex items-center gap-1.5 text-xs text-slate-400">
                      <Link2 className="h-3.5 w-3.5 text-slate-500" />
                      <span>
                        Reference ID:{" "}
                        <code className="font-mono text-slate-200">
                          {evidence.record_id}
                        </code>
                      </span>
                    </div>
                  )}
                </div>
              </div>

              <div className="overflow-hidden rounded-2xl border border-slate-800 bg-[#060911]">
                <div className="flex items-center justify-between border-b border-slate-800/80 bg-slate-900/60 px-4 py-2.5">
                  <h4 className="font-mono text-[10px] font-semibold uppercase tracking-[0.16em] text-slate-400">
                    Source Excerpt
                  </h4>
                  <span className="font-mono text-[10px] text-slate-500">
                    {evidence.normalized_text.length} chars
                  </span>
                </div>
                <pre className="whitespace-pre-wrap break-words p-4 font-mono text-xs leading-relaxed text-slate-200">
                  {evidence.normalized_text}
                </pre>
              </div>
            </>
          )}
        </div>
      </aside>
    </div>
  );
}
