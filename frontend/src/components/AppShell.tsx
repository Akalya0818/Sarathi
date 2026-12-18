import { useState, type ReactNode } from "react";
import {
  Activity,
  Database,
  GitBranch,
  Layers,
  LogOut,
  Menu,
  MessageSquareText,
  Radar,
  SearchCode,
  ShieldCheck,
  X,
} from "lucide-react";
import type { ReadinessResponse, WorkspaceOut } from "../api/client";

export type NavTab =
  | "overview"
  | "ask"
  | "sources"
  | "chunks"
  | "inspector"
  | "episodes";

const NAV_ITEMS: Array<{ id: NavTab; label: string; icon: typeof Activity }> = [
  { id: "overview", label: "Control Tower", icon: Activity },
  { id: "ask", label: "Signal Copilot", icon: MessageSquareText },
  { id: "sources", label: "Ingest Pipelines", icon: Database },
  { id: "chunks", label: "Vector Segments", icon: Layers },
  { id: "inspector", label: "Ranking Trace", icon: SearchCode },
  { id: "episodes", label: "Risk Dossiers", icon: GitBranch },
];

interface AppShellProps {
  activeTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  workspaces: WorkspaceOut[];
  activeWorkspaceId: string;
  onSelectWorkspace: (workspaceId: string) => void;
  username: string | null;
  onLogout: () => void;
  readiness: ReadinessResponse | null;
  backendError: string | null;
  children: ReactNode;
}

export function AppShell({
  activeTab,
  onSelectTab,
  workspaces,
  activeWorkspaceId,
  onSelectWorkspace,
  username,
  onLogout,
  readiness,
  backendError,
  children,
}: AppShellProps) {
  const [mobileOpen, setMobileOpen] = useState(false);

  const activeWorkspace = workspaces.find((w) => w.id === activeWorkspaceId);
  const systemOnline =
    (readiness?.status === "ready" || readiness?.status === "ok") &&
    readiness.database.connected &&
    readiness.database.pgvector_installed &&
    !backendError;

  return (
    <div className="bg-telemetry-grid flex min-h-screen flex-col text-slate-100">
      <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-[#080d19]/85 backdrop-blur-xl">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="flex flex-wrap items-center justify-between gap-3 py-3">
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={() => setMobileOpen(true)}
                aria-label="Open navigation menu"
                className="rounded-lg border border-slate-700/80 bg-slate-900/90 p-2 text-slate-300 transition hover:border-cyan-500/40 hover:text-white focus:outline-none focus:ring-2 focus:ring-cyan-500 md:hidden"
              >
                <Menu className="h-5 w-5" />
              </button>

              <div className="flex items-center gap-2.5">
                <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-cyan-400/30 bg-gradient-to-br from-cyan-500/20 to-indigo-500/20 text-cyan-300 shadow-inner shadow-cyan-500/10">
                  <Radar className="h-5 w-5" aria-hidden="true" />
                </div>
                <div className="flex items-center gap-2">
                  <span className="font-display text-lg font-bold tracking-tight text-white">
                    Meridian
                  </span>
                  <span className="hidden rounded border border-indigo-500/30 bg-indigo-500/10 px-1.5 py-0.5 font-mono text-[10px] font-medium tracking-wider text-indigo-300 uppercase sm:inline-block">
                    Signal Hub
                  </span>
                </div>
              </div>

              <div className="hidden h-5 w-px bg-slate-800 sm:block" />

              {workspaces.length > 0 ? (
                <div className="flex items-center gap-2">
                  <label htmlFor="workspace-select" className="sr-only">
                    Authorized workspace
                  </label>
                  <select
                    id="workspace-select"
                    value={activeWorkspaceId}
                    onChange={(e) => onSelectWorkspace(e.target.value)}
                    className="rounded-lg border border-slate-700/80 bg-slate-900/90 px-3 py-1.5 text-xs font-semibold text-slate-100 transition hover:border-cyan-500/40 focus:border-cyan-500 focus:outline-none focus:ring-2 focus:ring-cyan-500/25"
                  >
                    {workspaces.map((ws) => (
                      <option key={ws.id} value={ws.id} className="bg-slate-900">
                        {ws.name}
                      </option>
                    ))}
                  </select>
                </div>
              ) : (
                <span className="text-xs font-semibold text-slate-300">
                  Meridian Signal Hub
                </span>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              <div className="hidden items-center gap-2 rounded-full border border-slate-800 bg-slate-900/80 px-3 py-1 text-xs lg:inline-flex">
                <span
                  className={`h-2 w-2 rounded-full ${
                    systemOnline
                      ? "bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.8)]"
                      : "bg-amber-400"
                  }`}
                  aria-hidden="true"
                />
                <span className="font-medium text-slate-200">
                  {systemOnline ? "Cluster healthy" : "Cluster degraded"}
                </span>
                {readiness && (
                  <span className="border-l border-slate-700 pl-2 font-mono text-[11px] text-cyan-300/90">
                    {readiness.llm.provider} · {readiness.llm.model}
                  </span>
                )}
              </div>

              <span className="inline-flex items-center gap-1.5 rounded-full border border-cyan-500/25 bg-cyan-500/10 px-3 py-1 text-xs font-medium text-cyan-200">
                <ShieldCheck className="h-3.5 w-3.5 text-cyan-400" />
                {activeWorkspace?.is_synthetic !== false
                  ? "Sandboxed tenant"
                  : "Verified org tenant"}
              </span>

              {username && (
                <div className="flex items-center gap-2 rounded-full border border-slate-800 bg-slate-900/90 py-1 pr-1.5 pl-3">
                  <span className="font-mono text-xs font-medium text-slate-300">
                    {username}
                  </span>
                  <button
                    type="button"
                    onClick={onLogout}
                    className="inline-flex items-center gap-1 rounded-full border border-slate-700 bg-slate-800 px-2.5 py-0.5 text-xs font-medium text-slate-200 transition hover:border-rose-500/40 hover:bg-rose-500/10 hover:text-rose-200 focus:outline-none focus:ring-2 focus:ring-cyan-500"
                  >
                    <LogOut className="h-3 w-3" />
                    Log out
                  </button>
                </div>
              )}
            </div>
          </div>

          <nav
            aria-label="Primary navigation"
            className="hidden items-center gap-1.5 overflow-x-auto pb-2.5 md:flex"
          >
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const active = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => onSelectTab(item.id)}
                  aria-current={active ? "page" : undefined}
                  className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-semibold whitespace-nowrap transition-all focus:outline-none focus:ring-2 focus:ring-cyan-500 ${
                    active
                      ? "border border-cyan-500/40 bg-gradient-to-r from-cyan-500/20 to-indigo-500/20 text-white shadow-[0_0_20px_rgba(6,182,212,0.12)]"
                      : "border border-transparent text-slate-400 hover:border-slate-800 hover:bg-slate-900/70 hover:text-slate-100"
                  }`}
                >
                  <Icon
                    className={`h-3.5 w-3.5 shrink-0 ${
                      active ? "text-cyan-400" : "text-slate-500"
                    }`}
                    aria-hidden="true"
                  />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>
        </div>
      </header>

      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 flex md:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Mobile navigation"
        >
          <div className="flex h-full w-72 shrink-0 flex-col border-r border-slate-800 bg-[#0b1120] p-4 text-slate-100 shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-800 pb-4">
              <div className="flex items-center gap-2.5">
                <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-cyan-400/30 bg-cyan-500/15 text-cyan-300">
                  <Radar className="h-4 w-4" aria-hidden="true" />
                </div>
                <span className="font-display text-lg font-bold text-white">
                  Meridian
                </span>
              </div>
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                aria-label="Close navigation menu"
                className="rounded-lg border border-slate-800 p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <nav aria-label="Mobile primary navigation" className="mt-4 flex-1 space-y-1.5">
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                const active = activeTab === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => {
                      onSelectTab(item.id);
                      setMobileOpen(false);
                    }}
                    aria-current={active ? "page" : undefined}
                    className={`flex w-full items-center gap-3 rounded-lg px-3.5 py-2.5 text-left text-sm font-medium transition ${
                      active
                        ? "border border-cyan-500/40 bg-cyan-500/15 text-white"
                        : "text-slate-300 hover:bg-slate-900 hover:text-white"
                    }`}
                  >
                    <Icon
                      className={`h-4 w-4 shrink-0 ${
                        active ? "text-cyan-400" : "text-slate-500"
                      }`}
                      aria-hidden="true"
                    />
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </nav>

            <div className="border-t border-slate-800 pt-4 text-xs">
              <div className="flex items-center gap-2">
                <span
                  className={`h-2 w-2 rounded-full ${
                    systemOnline ? "bg-emerald-400" : "bg-amber-400"
                  }`}
                />
                <span className="text-slate-200">
                  {systemOnline ? "Cluster healthy" : "Cluster degraded"}
                </span>
              </div>
              {readiness && (
                <p className="mt-1 font-mono text-[11px] text-cyan-300/80">
                  {readiness.llm.provider} · {readiness.llm.model}
                </p>
              )}
            </div>
          </div>
          <div
            className="flex-1 bg-slate-950/70 backdrop-blur-xs"
            onClick={() => setMobileOpen(false)}
          />
        </div>
      )}

      <main className="flex-1 px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
        <div className="mx-auto max-w-7xl">{children}</div>
      </main>
    </div>
  );
}
