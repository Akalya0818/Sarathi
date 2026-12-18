import { useEffect, useRef, useState } from "react";
import {
  Calendar,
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
            : "Unable to verify permissions for this artifact."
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
      className="fixed inset-0 z-50 flex justify-end bg-slate-950/75 backdrop-blur-sm"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <aside
        role="dialog"
        aria-modal="true"
        aria-label="Evidence details"
        className="flex h-full w-full max-w-2xl flex-col border-l border-slate-800 bg-[#0b1120] text-slate-100 shadow-2xl"
      >
        <div className="flex items-center justify-between border-b border-slate-800 bg-[#0f172a]/90 px-6 py-4">
          <div className="flex items-center gap-3">
            {evidence && <SourceBadge sourceType={evidence.source_type} />}
            <div>
              <h2 className="text-sm font-semibold tracking-tight text-white">
                Verified Source Artifact
              </h2>
              <p className="text-[11px] text-slate-400">
                Live workspace ACL &amp; revision check
              </p>
            </div>
          </div>
          <button
            ref={closeBtnRef}
            type="button"
            onClick={onClose}
            aria-label="Close evidence drawer"
            className="rounded-lg border border-slate-700/80 bg-slate-800/70 p-1.5 text-slate-300 transition hover:border-cyan-500/40 hover:bg-slate-800 hover:text-white focus:outline-none focus:ring-2 focus:ring-cyan-500"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto p-6">
          {loading && (
            <div
              role="status"
              className="flex items-center gap-3 rounded-xl border border-cyan-500/20 bg-cyan-500/5 p-4 text-sm text-cyan-200"
            >
              <Loader2 className="h-4 w-4 animate-spin text-cyan-400" />
              <span>Verifying tenant access and fetching active revision...</span>
            </div>
          )}

          {error && (
            <div
              role="alert"
              className="flex items-start gap-3 rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-200"
            >
              <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
              <div>
                <p className="font-medium text-rose-100">Artifact access blocked</p>
                <p className="mt-1 text-xs text-rose-200/90">{error}</p>
              </div>
            </div>
          )}

          {evidence && (
            <>
              <div className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/75 p-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="rounded-md bg-slate-800 px-2 py-1 font-mono text-xs text-cyan-300">
                    {evidence.project_key} · {evidence.external_id}
                  </span>
                  <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-medium text-emerald-300">
                    Revision {evidence.revision_number}
                  </span>
                </div>

                <h3 className="text-base font-semibold text-white">
                  {evidence.title}
                </h3>

                <dl className="grid grid-cols-1 gap-3 border-t border-slate-800 pt-4 text-xs sm:grid-cols-2">
                  <div className="flex items-center gap-2 text-slate-300">
                    <User className="h-3.5 w-3.5 text-slate-500" />
                    <dt className="text-slate-400">Contributor:</dt>
                    <dd className="font-medium text-slate-100">
                      {evidence.author ?? "Unassigned"}
                    </dd>
                  </div>
                  <div className="flex items-center gap-2 text-slate-300">
                    <Calendar className="h-3.5 w-3.5 text-slate-500" />
                    <dt className="text-slate-400">Recorded at:</dt>
                    <dd className="font-medium text-slate-100">
                      {formatTimestamp(evidence.event_time)}
                    </dd>
                  </div>
                  <div className="flex items-center gap-2 text-slate-300">
                    <Calendar className="h-3.5 w-3.5 text-slate-500" />
                    <dt className="text-slate-400">Indexed at:</dt>
                    <dd className="font-medium text-slate-100">
                      {formatTimestamp(evidence.ingested_at)}
                    </dd>
                  </div>
                  <div className="flex items-center gap-2 text-slate-300">
                    <Hash className="h-3.5 w-3.5 text-slate-500" />
                    <dt className="text-slate-400">Checksum:</dt>
                    <dd className="font-mono text-cyan-300">
                      {evidence.content_hash.slice(0, 12)}
                    </dd>
                  </div>
                </dl>

                {Object.keys(loc).length > 0 && (
                  <div className="space-y-1.5 rounded-lg border border-slate-800 bg-slate-950/70 px-3.5 py-3 text-xs text-slate-300">
                    {typeof loc.repository === "string" && (
                      <div>
                        <span className="text-slate-400">Repository:</span>{" "}
                        <span className="font-medium text-slate-100">{loc.repository}</span>
                      </div>
                    )}
                    {typeof loc.path === "string" && (
                      <div>
                        <span className="text-slate-400">Path:</span>{" "}
                        <span className="font-mono text-cyan-300">{loc.path}</span>
                      </div>
                    )}
                    {typeof loc.line_start === "number" && (
                      <div>
                        <span className="text-slate-400">Line span:</span>{" "}
                        <span className="font-mono text-slate-100">
                          {loc.line_start}
                          {typeof loc.line_end === "number" ? `–${loc.line_end}` : ""}
                        </span>
                      </div>
                    )}
                    {typeof loc.conversation_id === "string" && (
                      <div>
                        <span className="text-slate-400">Thread ID:</span>{" "}
                        <span className="font-mono text-indigo-300">
                          {loc.conversation_id}
                        </span>
                      </div>
                    )}
                    {typeof loc.channel === "string" && (
                      <div>
                        <span className="text-slate-400">Channel:</span>{" "}
                        <span className="text-slate-100">{loc.channel}</span>
                      </div>
                    )}
                    {typeof loc.issue_key === "string" && (
                      <div>
                        <span className="text-slate-400">Ticket key:</span>{" "}
                        <span className="font-mono text-amber-300">{loc.issue_key}</span>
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
                      className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-500/30 bg-cyan-500/10 px-3 py-1.5 text-xs font-medium text-cyan-300 transition hover:bg-cyan-500/20 focus:outline-none focus:ring-2 focus:ring-cyan-500"
                    >
                      <ExternalLink className="h-3.5 w-3.5" />
                      Open external artifact
                    </a>
                  ) : (
                    <div className="inline-flex items-center gap-1.5 text-xs text-slate-400">
                      <Link2 className="h-3.5 w-3.5" />
                      <span>
                        Artifact UUID:{" "}
                        <code className="font-mono text-slate-200">
                          {evidence.record_id}
                        </code>
                      </span>
                    </div>
                  )}
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-900/75 p-5">
                <h4 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Artifact Body
                </h4>
                <pre className="whitespace-pre-wrap break-words rounded-lg border border-slate-800/80 bg-slate-950/80 p-4 font-mono text-xs leading-relaxed text-slate-200">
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
