import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  ArrowRight,
  FileCode2,
  KanbanSquare,
  Loader2,
  Lock,
  MessageSquare,
  Radar,
  RefreshCw,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import {
  ApiError,
  createDemoSession,
  fetchOverview,
  fetchReadiness,
  type OverviewOut,
  type QueryResponseOut,
  type ReadinessResponse,
  type WorkspaceOut,
} from "./api/client";
import { AppShell, type NavTab } from "./components/AppShell";
import { EvidenceDrawer } from "./components/EvidenceDrawer";
import {
  buildEntraAuthorizeUrl,
  clearEntraPkceStorage,
  exchangeEntraAuthCode,
  getFrontendAuthConfig,
  isEntraTokenExpired,
} from "./auth/entraPkce";
import { AskSarathiScreen } from "./screens/AskSarathiScreen";
import { ChunkExplorerScreen } from "./screens/ChunkExplorerScreen";
import { DataSourcesScreen } from "./screens/DataSourcesScreen";
import { DeliveryEpisodesScreen } from "./screens/DeliveryEpisodesScreen";
import { OverviewScreen } from "./screens/OverviewScreen";
import { RetrievalInspectorScreen } from "./screens/RetrievalInspectorScreen";

const WORKSPACE_ROLES = [
  {
    username: "demo-analyst",
    label: "Delivery Analyst",
    description: "Payment Platform workspace · GitHub, Teams & Jira",
    accent: "from-cyan-500/20 to-indigo-500/15 border-cyan-400/30 hover:border-cyan-300/60",
    badge: "payment-reader",
  },
  {
    username: "demo-restricted",
    label: "Security Reader",
    description: "Security & Compliance workspace · Isolated RLS scope",
    accent: "from-violet-500/20 to-rose-500/15 border-violet-400/30 hover:border-violet-300/60",
    badge: "security-reader",
  },
];

export default function App() {
  const [readiness, setReadiness] = useState<ReadinessResponse | null>(null);
  const [backendError, setBackendError] = useState<string | null>(null);

  const [token, setToken] = useState<string | null>(null);
  const [tokenExpiresAtMs, setTokenExpiresAtMs] = useState<number | null>(null);
  const [username, setUsername] = useState<string | null>(null);
  const [workspaces, setWorkspaces] = useState<WorkspaceOut[]>([]);
  const [activeWorkspaceId, setActiveWorkspaceId] = useState<string>("");

  const [authLoading, setAuthLoading] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);

  const [activeTab, setActiveTab] = useState<NavTab>("overview");
  const [overview, setOverview] = useState<OverviewOut | null>(null);

  const [lastQuestion, setLastQuestion] = useState<string | null>(null);
  const [lastQueryResult, setLastQueryResult] = useState<QueryResponseOut | null>(
    null
  );
  const [evidenceRecordId, setEvidenceRecordId] = useState<string | null>(null);

  const loadReadiness = useCallback(async () => {
    try {
      const res = await fetchReadiness();
      setReadiness(res);
      setBackendError(null);
    } catch (err) {
      setReadiness(null);
      setBackendError(
        err instanceof Error ? err.message : "Backend service unreachable"
      );
    }
  }, []);

  useEffect(() => {
    void loadReadiness();
  }, [loadReadiness]);

  const refreshOverview = useCallback(async () => {
    if (!token || !activeWorkspaceId) return;
    try {
      const ov = await fetchOverview(token, activeWorkspaceId);
      setOverview(ov);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setToken(null);
        setUsername(null);
        setWorkspaces([]);
        setActiveWorkspaceId("");
      }
    }
  }, [token, activeWorkspaceId]);

  useEffect(() => {
    void refreshOverview();
  }, [refreshOverview]);

  const clearCachedWorkspaceData = useCallback(() => {
    setOverview(null);
    setLastQuestion(null);
    setLastQueryResult(null);
    setEvidenceRecordId(null);
  }, []);

  const authConfig = getFrontendAuthConfig();

  const handleLogin = async (principalName: string) => {
    if (authConfig.mode === "enterprise") {
      setAuthError("Demo authentication is disabled in enterprise mode.");
      return;
    }
    setAuthLoading(true);
    setAuthError(null);
    clearCachedWorkspaceData();
    try {
      const session = await createDemoSession(principalName);
      setToken(session.token);
      setUsername(session.username);
      setWorkspaces(session.workspaces);
      setActiveWorkspaceId(session.workspaces[0]?.id ?? "");
      setActiveTab("overview");
    } catch (err) {
      setAuthError(
        err instanceof Error ? err.message : "Unable to start demo session"
      );
    } finally {
      setAuthLoading(false);
    }
  };

  const handleEntraSignIn = async () => {
    setAuthLoading(true);
    setAuthError(null);
    try {
      const state = crypto.randomUUID();
      const { url, codeVerifier } = await buildEntraAuthorizeUrl(authConfig, state);
      sessionStorage.setItem("sarathi_pkce_verifier", codeVerifier);
      sessionStorage.setItem("sarathi_pkce_state", state);
      window.location.assign(url);
    } catch (err) {
      setAuthError(
        err instanceof Error ? err.message : "Enterprise sign-in unavailable"
      );
      setAuthLoading(false);
    }
  };

  const handleLogout = useCallback(() => {
    clearCachedWorkspaceData();
    clearEntraPkceStorage();
    setToken(null);
    setTokenExpiresAtMs(null);
    setUsername(null);
    setWorkspaces([]);
    setActiveWorkspaceId("");
  }, [clearCachedWorkspaceData]);

  useEffect(() => {
    if (authConfig.mode !== "enterprise" || typeof window === "undefined") return;
    const params = new URLSearchParams(window.location.search);
    const code = params.get("code");
    const state = params.get("state");
    if (!code || !state) return;
    const expectedState = sessionStorage.getItem("sarathi_pkce_state") ?? "";
    const codeVerifier = sessionStorage.getItem("sarathi_pkce_verifier") ?? "";
    clearEntraPkceStorage();
    window.history.replaceState({}, document.title, window.location.pathname);
    setAuthLoading(true);
    setAuthError(null);
    void exchangeEntraAuthCode(authConfig, {
      code,
      state,
      expectedState,
      codeVerifier,
    })
      .then((session) => {
        setToken(session.accessToken);
        setTokenExpiresAtMs(session.expiresAtMs);
        setUsername("entra-user");
      })
      .catch((err) => {
        setAuthError(
          err instanceof Error ? err.message : "Enterprise sign-in failed"
        );
      })
      .finally(() => {
        setAuthLoading(false);
      });
  }, [authConfig]);

  useEffect(() => {
    if (!token || tokenExpiresAtMs === null) return;
    if (isEntraTokenExpired(tokenExpiresAtMs)) {
      handleLogout();
      setAuthError("Enterprise session expired. Please sign in again.");
    }
  }, [token, tokenExpiresAtMs, handleLogout]);

  const handleSelectWorkspace = useCallback(
    (wsId: string) => {
      if (wsId === activeWorkspaceId) return;
      clearCachedWorkspaceData();
      setActiveWorkspaceId(wsId);
    },
    [activeWorkspaceId, clearCachedWorkspaceData]
  );

  // Unauthenticated Asymmetric Hero Split
  if (!token || !activeWorkspaceId) {
    const isReady =
      (readiness?.status === "ready" || readiness?.status === "ok") &&
      !backendError;

    return (
      <div className="sarathi-grid-bg flex min-h-screen items-center justify-center px-4 py-10 text-slate-100 sm:px-8">
        <div className="mx-auto grid w-full max-w-5xl items-center gap-8 lg:grid-cols-12">
          {/* Left editorial signal hero */}
          <section className="space-y-6 lg:col-span-7">
            <div className="inline-flex items-center gap-2 rounded-full border border-cyan-400/25 bg-cyan-400/10 px-3 py-1 font-mono text-[11px] font-medium text-cyan-200">
              <Sparkles className="h-3 w-3 text-cyan-300" />
              <span>HYBRID RAG · PGVECTOR + RRF + ONNX</span>
            </div>

            <div className="space-y-3">
              <div className="flex items-center gap-3">
                <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-cyan-400 to-indigo-500 text-slate-950 shadow-[0_0_32px_-4px_rgba(34,211,238,0.65)]">
                  <Radar className="h-6 w-6" aria-hidden="true" />
                </div>
                <span className="font-display text-3xl font-bold tracking-tight text-white sm:text-4xl">
                  Sarathi
                </span>
              </div>
              <h1 className="font-display text-4xl font-bold leading-[1.08] tracking-tight text-white sm:text-5xl">
                Every delivery signal,{" "}
                <span className="bg-gradient-to-r from-cyan-300 via-sky-300 to-indigo-300 bg-clip-text text-transparent">
                  fused &amp; citation-locked.
                </span>
              </h1>
              <p className="max-w-lg text-sm leading-relaxed text-slate-400">
                Unify engineering policies, standup blockers, and issue histories
                inside one row-level-secured command surface with zero fabricated
                claims.
              </p>
            </div>

            {/* Visual 3-Source Signal Flow Strip */}
            <div className="glass-panel rounded-2xl p-4 sm:p-5">
              <div className="grid grid-cols-3 gap-2.5 sm:gap-3">
                <div className="rounded-xl border border-violet-400/25 bg-violet-500/10 p-3">
                  <FileCode2 className="h-4 w-4 text-violet-300" />
                  <div className="mt-2 font-display text-xs font-semibold text-white">
                    GitHub
                  </div>
                  <div className="mt-0.5 font-mono text-[10px] text-violet-200/80">
                    Policies &amp; gates
                  </div>
                </div>
                <div className="rounded-xl border border-cyan-400/25 bg-cyan-500/10 p-3">
                  <MessageSquare className="h-4 w-4 text-cyan-300" />
                  <div className="mt-2 font-display text-xs font-semibold text-white">
                    Teams
                  </div>
                  <div className="mt-0.5 font-mono text-[10px] text-cyan-200/80">
                    Blockers &amp; threads
                  </div>
                </div>
                <div className="rounded-xl border border-amber-400/25 bg-amber-500/10 p-3">
                  <KanbanSquare className="h-4 w-4 text-amber-300" />
                  <div className="mt-2 font-display text-xs font-semibold text-white">
                    Jira
                  </div>
                  <div className="mt-0.5 font-mono text-[10px] text-amber-200/80">
                    Tickets &amp; logs
                  </div>
                </div>
              </div>
              <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-800/80 pt-3 font-mono text-[10px] text-slate-400">
                <span>RLS-Enforced Retrieval</span>
                <span className="text-cyan-300">bge-small-en-v1.5 · MiniLM Rerank</span>
              </div>
            </div>
          </section>

          {/* Right Frosted Access Gate */}
          <section className="glass-panel rounded-3xl p-6 sm:p-7 lg:col-span-5 space-y-5">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="font-display text-lg font-semibold text-white">
                  Access Gate
                </h2>
                <p className="mt-0.5 text-xs text-slate-400">
                  Choose an authorized workspace session
                </p>
              </div>
              <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-slate-700/80 bg-slate-900/90 text-cyan-300">
                <Lock className="h-4 w-4" />
              </div>
            </div>

            {/* Live backend status pill */}
            <div className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-950/70 px-3.5 py-2.5 text-xs">
              <div className="flex items-center gap-2.5">
                <span
                  className={`h-2 w-2 rounded-full ${
                    isReady
                      ? "bg-teal-400 shadow-[0_0_10px_#2dd4bf]"
                      : "bg-amber-400"
                  }`}
                />
                <span className="font-medium text-slate-200">
                  {backendError
                    ? "Backend unavailable"
                    : isReady
                    ? `Backend ready (${readiness.llm.model})`
                    : "Checking backend..."}
                </span>
              </div>
              <button
                type="button"
                onClick={() => void loadReadiness()}
                aria-label="Retry backend health check"
                className="rounded-lg p-1 text-slate-400 transition-colors hover:bg-slate-800 hover:text-cyan-300"
              >
                <RefreshCw className="h-3.5 w-3.5" />
              </button>
            </div>

            {backendError && (
              <div
                role="alert"
                className="flex items-start gap-2.5 rounded-xl border border-rose-500/35 bg-rose-500/12 p-3 text-xs text-rose-200"
              >
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
                <span>{backendError}</span>
              </div>
            )}

            {authError && (
              <div
                role="alert"
                className="flex items-start gap-2.5 rounded-xl border border-rose-500/35 bg-rose-500/12 p-3 text-xs text-rose-200"
              >
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
                <span>{authError}</span>
              </div>
            )}

            {authConfig.mode === "enterprise" ? (
              <div className="space-y-3">
                <p className="font-mono text-[10px] font-semibold uppercase tracking-[0.16em] text-slate-400">
                  Enterprise SSO
                </p>
                <button
                  type="button"
                  disabled={authLoading}
                  onClick={() => void handleEntraSignIn()}
                  className="group flex w-full items-center justify-between rounded-2xl border border-cyan-400/30 bg-gradient-to-r from-cyan-500/15 to-indigo-500/15 px-4 py-3.5 text-left transition-all hover:border-cyan-300/60 disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-cyan-400"
                >
                  <div>
                    <div className="text-sm font-semibold text-white">
                      Sign in with Microsoft Entra
                    </div>
                    <div className="mt-0.5 text-xs text-slate-400">
                      Authorization Code + PKCE
                    </div>
                  </div>
                  {authLoading ? (
                    <Loader2 className="h-4 w-4 animate-spin text-cyan-300" />
                  ) : (
                    <ShieldCheck className="h-4 w-4 text-cyan-300" />
                  )}
                </button>
              </div>
            ) : (
              <div className="space-y-3">
                <p className="font-mono text-[10px] font-semibold uppercase tracking-[0.16em] text-slate-400">
                  Select Role
                </p>
                {WORKSPACE_ROLES.map((p) => (
                  <button
                    key={p.username}
                    type="button"
                    disabled={authLoading}
                    onClick={() => void handleLogin(p.username)}
                    className={`group flex w-full items-center justify-between rounded-2xl border bg-gradient-to-r px-4 py-3.5 text-left transition-all disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-cyan-400 ${p.accent}`}
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-display text-sm font-semibold text-white">
                          {p.label}
                        </span>
                        <span className="rounded-md bg-slate-950/60 px-1.5 py-0.5 font-mono text-[10px] text-slate-300">
                          {p.badge}
                        </span>
                      </div>
                      <div className="mt-1 text-xs text-slate-300/80">
                        {p.description}
                      </div>
                    </div>
                    {authLoading ? (
                      <Loader2 className="h-4 w-4 shrink-0 animate-spin text-cyan-300" />
                    ) : (
                      <ArrowRight className="h-4 w-4 shrink-0 text-slate-300 transition-transform group-hover:translate-x-0.5 group-hover:text-cyan-200" />
                    )}
                  </button>
                ))}
              </div>
            )}

            <div className="border-t border-slate-800/80 pt-3 font-mono text-[10px] text-slate-500">
              Synthetic-only guard active · Loopback session
            </div>
          </section>
        </div>
      </div>
    );
  }

  return (
    <AppShell
      activeTab={activeTab}
      onSelectTab={setActiveTab}
      workspaces={workspaces}
      activeWorkspaceId={activeWorkspaceId}
      onSelectWorkspace={handleSelectWorkspace}
      username={username}
      onLogout={handleLogout}
      readiness={readiness}
      backendError={backendError}
    >
      {activeTab === "overview" && (
        <OverviewScreen
          token={token}
          workspaceId={activeWorkspaceId}
          readiness={readiness}
          onAuthExpired={handleLogout}
          onNavigateToEpisodes={() => setActiveTab("episodes")}
        />
      )}

      {activeTab === "ask" && (
        <AskSarathiScreen
          token={token}
          workspaceId={activeWorkspaceId}
          overview={overview}
          lastResult={lastQueryResult}
          onResult={(q, res) => {
            setLastQuestion(q);
            setLastQueryResult(res);
          }}
          onOpenEvidence={(rid) => setEvidenceRecordId(rid)}
          onOpenInspector={() => setActiveTab("inspector")}
          onAuthExpired={handleLogout}
        />
      )}

      {activeTab === "sources" && (
        <DataSourcesScreen
          token={token}
          workspaceId={activeWorkspaceId}
          onAuthExpired={handleLogout}
          onDataUpdated={() => void refreshOverview()}
        />
      )}

      {activeTab === "chunks" && (
        <ChunkExplorerScreen
          token={token}
          workspaceId={activeWorkspaceId}
          overview={overview}
          onOpenEvidence={(rid) => setEvidenceRecordId(rid)}
          onAuthExpired={handleLogout}
        />
      )}

      {activeTab === "inspector" && (
        <RetrievalInspectorScreen
          question={lastQuestion}
          lastResult={lastQueryResult}
          onOpenEvidence={(rid) => setEvidenceRecordId(rid)}
          onGoToAsk={() => setActiveTab("ask")}
        />
      )}

      {activeTab === "episodes" && (
        <DeliveryEpisodesScreen
          token={token}
          workspaceId={activeWorkspaceId}
          onOpenEvidence={(rid) => setEvidenceRecordId(rid)}
          onAuthExpired={handleLogout}
        />
      )}

      <EvidenceDrawer
        recordId={evidenceRecordId}
        workspaceId={activeWorkspaceId}
        token={token}
        onClose={() => setEvidenceRecordId(null)}
        onAuthExpired={handleLogout}
      />
    </AppShell>
  );
}
