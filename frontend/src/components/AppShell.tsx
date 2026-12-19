import { useState, type ReactNode } from "react";
import {
  Activity,
  ChevronDown,
  Cpu,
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

const NAV_ITEMS: Array<{
  id: NavTab;
  label: string;
  shortLabel: string;
  icon: typeof Activity;
}> = [
  { id: "overview", label: "Overview", shortLabel: "Overview", icon: Activity },
  { id: "ask", label: "Ask Sarathi", shortLabel: "Ask", icon: MessageSquareText },
  { id: "sources", label: "Data Sources", shortLabel: "Sources", icon: Database },
  { id: "chunks", label: "Chunk Explorer", shortLabel: "Chunks", icon: Layers },
  { id: "inspector", label: "Retrieval Inspector", shortLabel: "Inspector", icon: SearchCode },
  { id: "episodes", label: "Delivery Episodes", shortLabel: "Episodes", icon: GitBranch },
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
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const activeWorkspace = workspaces.find((w) => w.id === activeWorkspaceId);
  const systemOnline =
    (readiness?.status === "ready" || readiness?.status === "ok") &&
    readiness.database.connected &&
    readiness.database.pgvector_installed &&
    !backendError;

  const initials = (username ?? "S")
    .split(/[-_.\s]+/)
    .map((p) => p[0]?.toUpperCase() ?? "")
    .join("")
    .slice(0, 2);

  return (
    <div className="sarathi-grid-bg flex min-h-screen flex-col text-slate-100">
      {/* Floating Top Command Bar */}
      <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-[#080b12]/80 backdrop-blur-xl">
        <div className="mx-auto flex max-w-[1440px] items-center justify-between gap-3 px-4 py-3 sm:px-6">
          {/* Brand + Workspace selector */}
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => onSelectTab("overview")}
              className="group flex items-center gap-2.5 focus:outline-none"
            >
              <div className="relative flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-cyan-400 to-indigo-500 text-slate-950 shadow-[0_0_20px_-4px_rgba(34,211,238,0.65)] transition-transform group-hover:scale-105">
                <Radar className="h-4.5 w-4.5" aria-hidden="true" />
              </div>
              <div className="hidden text-left sm:block">
                <div className="font-display text-sm font-bold tracking-wider text-white uppercase">
                  Sarathi
                </div>
                <div className="font-mono text-[10px] tracking-[0.18em] text-cyan-300/80 uppercase">
                  Command
                </div>
              </div>
            </button>

            <span className="hidden h-5 w-px bg-slate-800 sm:block" aria-hidden="true" />

            {workspaces.length > 0 && (
              <div className="relative">
                <label htmlFor="workspace-select" className="sr-only">
                  Authorized workspace
                </label>
                <select
                  id="workspace-select"
                  value={activeWorkspaceId}
                  onChange={(e) => onSelectWorkspace(e.target.value)}
                  className="appearance-none rounded-lg border border-slate-700/80 bg-slate-900/90 py-1.5 pl-3 pr-8 text-xs font-semibold text-slate-100 transition-colors hover:border-cyan-400/50 focus:border-cyan-400 focus:outline-none focus:ring-2 focus:ring-cyan-400/20"
                >
                  {workspaces.map((ws) => (
                    <option key={ws.id} value={ws.id} className="bg-slate-900 text-slate-100">
                      {ws.name}
                    </option>
                  ))}
                </select>
                <ChevronDown className="pointer-events-none absolute right-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
              </div>
            )}
          </div>

          {/* Center Pill Navigation (Desktop) */}
          <nav
            aria-label="Primary navigation"
            className="hidden items-center gap-1 rounded-full border border-slate-800/90 bg-slate-900/80 p-1 lg:flex"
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
                  className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium transition-all focus:outline-none focus:ring-2 focus:ring-cyan-400/50 ${
                    active
                      ? "bg-gradient-to-r from-cyan-400/20 to-indigo-400/20 text-cyan-200 ring-1 ring-cyan-400/40 shadow-[0_0_16px_-6px_rgba(34,211,238,0.6)]"
                      : "text-slate-400 hover:bg-slate-800/70 hover:text-slate-100"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>

          {/* Right status + profile controls */}
          <div className="flex items-center gap-2">
            <span
              className={`hidden items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium xl:inline-flex ${
                systemOnline
                  ? "border-teal-400/30 bg-teal-500/10 text-teal-200"
                  : "border-amber-400/30 bg-amber-500/10 text-amber-200"
              }`}
            >
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  systemOnline ? "bg-teal-400 animate-pulse" : "bg-amber-400"
                }`}
              />
              {systemOnline ? "Live" : "Degraded"}
            </span>

            <span className="hidden items-center gap-1 rounded-full border border-indigo-400/25 bg-indigo-500/10 px-2.5 py-1 text-[11px] font-medium text-indigo-200 md:inline-flex">
              <ShieldCheck className="h-3 w-3 text-indigo-300" />
              {activeWorkspace?.is_synthetic !== false ? "Isolated" : "Tenant"}
            </span>

            {username && (
              <div className="flex items-center gap-1.5 rounded-full border border-slate-800 bg-slate-900/90 py-1 pl-1.5 pr-1.5">
                <span
                  aria-hidden="true"
                  className="flex h-6 w-6 items-center justify-center rounded-full bg-gradient-to-br from-indigo-500 to-cyan-500 text-[10px] font-bold text-slate-950"
                >
                  {initials}
                </span>
                <span className="hidden max-w-[110px] truncate text-xs font-medium text-slate-200 sm:inline">
                  {username}
                </span>
                <button
                  type="button"
                  onClick={onLogout}
                  title="Sign out"
                  aria-label="Sign out"
                  className="inline-flex h-6 w-6 items-center justify-center rounded-full text-slate-400 transition-colors hover:bg-rose-500/20 hover:text-rose-300 focus:outline-none focus:ring-2 focus:ring-rose-400"
                >
                  <LogOut className="h-3.5 w-3.5" />
                </button>
              </div>
            )}

            <button
              type="button"
              onClick={() => setMobileMenuOpen((v) => !v)}
              aria-label={mobileMenuOpen ? "Close navigation menu" : "Open navigation menu"}
              className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-slate-800 bg-slate-900/90 text-slate-300 hover:border-cyan-400/40 hover:text-white lg:hidden"
            >
              {mobileMenuOpen ? <X className="h-4.5 w-4.5" /> : <Menu className="h-4.5 w-4.5" />}
            </button>
          </div>
        </div>

        {/* Tablet/Mobile Slide-down Navigation Grid */}
        {mobileMenuOpen && (
          <nav
            aria-label="Mobile navigation"
            className="grid grid-cols-2 gap-2 border-t border-slate-800/80 bg-[#0b101b]/95 p-3 sm:grid-cols-3 lg:hidden"
          >
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const active = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => {
                    onSelectTab(item.id);
                    setMobileMenuOpen(false);
                  }}
                  aria-current={active ? "page" : undefined}
                  className={`flex items-center gap-2 rounded-xl border px-3 py-2.5 text-left text-xs font-medium transition-all ${
                    active
                      ? "border-cyan-400/40 bg-cyan-400/15 text-cyan-200"
                      : "border-slate-800 bg-slate-900/60 text-slate-300 hover:border-slate-700 hover:text-white"
                  }`}
                >
                  <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>
        )}
      </header>

      {/* Main Content Canvas */}
      <main className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-6 pb-20 sm:px-6 lg:py-8">
        {children}
      </main>

      {/* Bottom Telemetry Status Dock (Desktop) */}
      <footer className="sticky bottom-0 z-20 hidden border-t border-slate-800/80 bg-[#080b12]/85 px-6 py-2 text-[11px] text-slate-400 backdrop-blur-xl md:block">
        <div className="mx-auto flex max-w-[1440px] items-center justify-between gap-4 font-mono">
          <div className="flex items-center gap-4">
            <span className="inline-flex items-center gap-1.5">
              <span
                className={`h-2 w-2 rounded-full ${
                  systemOnline ? "bg-teal-400 shadow-[0_0_8px_#2dd4bf]" : "bg-amber-400"
                }`}
              />
              {systemOnline ? "PG + pgvector online" : "Database degraded"}
            </span>
            {readiness?.database.runtime_role && (
              <span className="text-slate-500">
                role: <span className="text-slate-300">{readiness.database.runtime_role}</span>
              </span>
            )}
            {readiness?.database.pgvector_version && (
              <span className="text-slate-500">
                vector: <span className="text-slate-300">v{readiness.database.pgvector_version}</span>
              </span>
            )}
          </div>
          <div className="flex items-center gap-4">
            {readiness && (
              <>
                <span className="inline-flex items-center gap-1.5 text-slate-400">
                  <Cpu className="h-3 w-3 text-cyan-400" />
                  {readiness.hardware_profile}
                </span>
                <span className="text-slate-300">
                  {readiness.llm.provider} :: <span className="text-cyan-300">{readiness.llm.model}</span>
                </span>
              </>
            )}
          </div>
        </div>
      </footer>

      {/* Mobile Bottom Dock */}
      <nav
        aria-label="Quick navigation"
        className="fixed inset-x-0 bottom-0 z-20 flex items-center justify-around border-t border-slate-800/90 bg-[#080b12]/95 px-2 py-2 backdrop-blur-xl md:hidden"
      >
        {NAV_ITEMS.slice(0, 5).map((item) => {
          const Icon = item.icon;
          const active = activeTab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onSelectTab(item.id)}
              className={`flex flex-col items-center gap-0.5 rounded-lg px-2 py-1 text-[10px] font-medium ${
                active ? "text-cyan-300" : "text-slate-400"
              }`}
            >
              <Icon className="h-4 w-4" aria-hidden="true" />
              <span>{item.shortLabel}</span>
            </button>
          );
        })}
      </nav>
    </div>
  );
}
