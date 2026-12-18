import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  ArrowRight,
  Database,
  GitBranch,
  Layers,
  Loader2,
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
    label: "Release Operations Lead",
    description: "Payment Platform · Full Cross-Source Scope",
    badge: "Full Scope",
  },
  {
    username: "demo-restricted",
    label: "Compliance & Audit Viewer",
    description: "Security & Compliance · Restricted Scope",
    badge: "Audited Scope",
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

  if (!token || !activeWorkspaceId) {
    const readyOk =
      (readiness?.status === "ready" || readiness?.status === "ok") && !backendError;

    return (
      <div className="bg-telemetry-grid flex min-h-screen items-center justify-center px-4 py-10 text-slate-100">
        <div className="grid w-full max-w-5xl overflow-hidden rounded-2xl border border-slate-800/90 bg-[#0b1120]/90 shadow-[0_25px_70px_-15px_rgba(0,0,0,0.8)] backdrop-blur-xl lg:grid-cols-12">
          {/* Left Hero / Platform Overview */}
          <div className="flex flex-col justify-between border-b border-slate-800/80 bg-gradient-to-br from-slate-900/95 via-[#0b1326] to-[#081526] p-8 lg:col-span-7 lg:border-r lg:border-b-0 lg:p-10">
            <div className="space-y-6">
              <div className="flex items-center gap-3">
                <div className="flex h-11 w-11 items-center justify-center rounded-xl border border-cyan-400/30 bg-cyan-500/15 text-cyan-300 shadow-[0_0_24px_rgba(6,182,212,0.2)]">
                  <Radar className="h-6 w-6" aria-hidden="true" />
                </div>
                <div>
                  <h1 className="font-display text-2xl font-bold tracking-tight text-white">
                    Meridian
                  </h1>
                  <p className="font-mono text-xs tracking-wider text-cyan-300/80 uppercase">
                    Release Signal Hub
                  </p>
                </div>
              </div>

              <div className="space-y-3">
                <h2 className="font-display text-3xl leading-tight font-bold tracking-tight text-white">
                  Every launch blocker, commitment, and spec reconciled before release day.
                </h2>
                <p className="text-sm leading-relaxed text-slate-400">
                  Meridian indexes repository policies, chat standups, and issue
                  trackers into a unified vector-and-lexical engine with row-level
                  workspace isolation and line-level evidence verification.
                </p>
              </div>

              <div className="grid gap-3 sm:grid-cols-3">
                <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3.5">
                  <Database className="h-4 w-4 text-sky-400" />
                  <p className="mt-2 text-xs font-semibold text-slate-100">
                    Dual-Index Search
                  </p>
                  <p className="mt-0.5 text-[11px] text-slate-400">
                    Dense vectors + SQL full-text
                  </p>
                </div>
                <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3.5">
                  <Layers className="h-4 w-4 text-indigo-400" />
                  <p className="mt-2 text-xs font-semibold text-slate-100">
                    Parent-Child Segments
                  </p>
                  <p className="mt-0.5 text-[11px] text-slate-400">
                    Context headers + reranker
                  </p>
                </div>
                <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3.5">
                  <GitBranch className="h-4 w-4 text-amber-400" />
                  <p className="mt-2 text-xs font-semibold text-slate-100">
                    Risk Dossiers
                  </p>
                  <p className="mt-0.5 text-[11px] text-slate-400">
                    Verified facts vs risk flags
                  </p>
                </div>
              </div>
            </div>

            <div className="mt-8 flex items-center justify-between rounded-xl border border-slate-800 bg-slate-950/70 px-4 py-3 text-xs">
              <div className="flex items-center gap-2.5">
                <span
                  className={`h-2.5 w-2.5 rounded-full ${
                    readyOk
                      ? "bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.8)]"
                      : "bg-amber-400"
                  }`}
                />
                <span className="font-medium text-slate-200">
                  {backendError
                    ? "Engine offline"
                    : readyOk
                    ? `Engine active (${readiness.llm.model})`
                    : "Probing engine health..."}
                </span>
              </div>
              <button
                type="button"
                onClick={() => void loadReadiness()}
                aria-label="Retry backend health check"
                className="rounded-md border border-slate-800 bg-slate-900 p-1.5 text-slate-400 transition hover:border-cyan-500/40 hover:text-cyan-300"
              >
                <RefreshCw className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>

          {/* Right Sign-in Panel */}
          <div className="flex flex-col justify-center space-y-5 bg-[#0a0f1c] p-8 lg:col-span-5 lg:p-10">
            <div>
              <div className="inline-flex items-center gap-1.5 rounded-full border border-cyan-500/25 bg-cyan-500/10 px-2.5 py-0.5 text-[11px] font-medium text-cyan-300">
                <Sparkles className="h-3 w-3" />
                Session Portal
              </div>
              <h3 className="mt-3 font-display text-xl font-semibold text-white">
                Enter Workspace
              </h3>
              <p className="mt-1 text-xs text-slate-400">
                Select an authorized operator profile to inspect live release telemetry.
              </p>
            </div>

            {backendError && (
              <div
                role="alert"
                className="flex items-start gap-2.5 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3.5 text-xs text-rose-200"
              >
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
                <span>{backendError}</span>
              </div>
            )}

            {authError && (
              <div
                role="alert"
                className="flex items-start gap-2.5 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3.5 text-xs text-rose-200"
              >
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
                <span>{authError}</span>
              </div>
            )}

            {authConfig.mode === "enterprise" ? (
              <div className="space-y-3">
                <p className="text-[11px] font-semibold tracking-wider text-slate-400 uppercase">
                  Organizational SSO
                </p>
                <button
                  type="button"
                  disabled={authLoading}
                  onClick={() => void handleEntraSignIn()}
                  className="group flex w-full items-center justify-between rounded-xl border border-slate-800 bg-slate-900/80 px-4 py-3.5 text-left transition hover:border-cyan-500/50 hover:bg-slate-900 disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-cyan-500"
                >
                  <div>
                    <div className="text-sm font-semibold text-white">
                      Authenticate with Microsoft Entra
                    </div>
                    <div className="mt-0.5 text-xs text-slate-400">
                      PKCE organizational single sign-on
                    </div>
                  </div>
                  {authLoading ? (
                    <Loader2 className="h-4 w-4 animate-spin text-cyan-400" />
                  ) : (
                    <ShieldCheck className="h-4 w-4 text-cyan-400 transition-transform group-hover:translate-x-0.5" />
                  )}
                </button>
              </div>
            ) : (
              <div className="space-y-3">
                <p className="text-[11px] font-semibold tracking-wider text-slate-400 uppercase">
                  Operator Profiles
                </p>
                {WORKSPACE_ROLES.map((p) => (
                  <button
                    key={p.username}
                    type="button"
                    disabled={authLoading}
                    onClick={() => void handleLogin(p.username)}
                    className="group flex w-full items-center justify-between rounded-xl border border-slate-800 bg-slate-900/80 px-4 py-3.5 text-left transition hover:border-cyan-500/50 hover:bg-slate-900 hover:shadow-[0_0_24px_rgba(6,182,212,0.1)] disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-cyan-500"
                  >
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-semibold text-white">
                          {p.label}
                        </span>
                        <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-cyan-300">
                          {p.badge}
                        </span>
                      </div>
                      <div className="text-xs text-slate-400">
                        {p.description}
                      </div>
                    </div>
                    {authLoading ? (
                      <Loader2 className="h-4 w-4 animate-spin text-cyan-400" />
                    ) : (
                      <ArrowRight className="h-4 w-4 text-slate-500 transition group-hover:translate-x-0.5 group-hover:text-cyan-400" />
                    )}
                  </button>
                ))}
              </div>
            )}
          </div>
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
