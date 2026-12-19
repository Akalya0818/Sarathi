import { FileCode2, KanbanSquare, MessageSquare } from "lucide-react";
import { formatSourceLabel } from "../utils/sanitize";

export function SourceIcon({
  sourceType,
  className = "h-4 w-4",
}: {
  sourceType: string;
  className?: string;
}) {
  switch (sourceType) {
    case "github":
      return <FileCode2 className={className} aria-hidden="true" />;
    case "teams":
      return <MessageSquare className={className} aria-hidden="true" />;
    case "jira":
      return <KanbanSquare className={className} aria-hidden="true" />;
    default:
      return <FileCode2 className={className} aria-hidden="true" />;
  }
}

export function getSourceTheme(sourceType: string) {
  switch (sourceType) {
    case "github":
      return {
        badge:
          "border-violet-400/30 bg-violet-500/12 text-violet-200",
        icon: "text-violet-300",
        dot: "bg-violet-400",
        glow: "shadow-[0_0_16px_-4px_rgba(167,139,250,0.45)]",
        bar: "bg-gradient-to-r from-violet-500 to-indigo-400",
        accentBorder: "border-l-violet-400",
        softBg: "bg-violet-500/10 border-violet-400/20",
      };
    case "teams":
      return {
        badge: "border-cyan-400/30 bg-cyan-500/12 text-cyan-200",
        icon: "text-cyan-300",
        dot: "bg-cyan-400",
        glow: "shadow-[0_0_16px_-4px_rgba(34,211,238,0.45)]",
        bar: "bg-gradient-to-r from-cyan-400 to-sky-400",
        accentBorder: "border-l-cyan-400",
        softBg: "bg-cyan-500/10 border-cyan-400/20",
      };
    case "jira":
      return {
        badge: "border-amber-400/30 bg-amber-500/12 text-amber-200",
        icon: "text-amber-300",
        dot: "bg-amber-400",
        glow: "shadow-[0_0_16px_-4px_rgba(251,191,36,0.45)]",
        bar: "bg-gradient-to-r from-amber-400 to-orange-400",
        accentBorder: "border-l-amber-400",
        softBg: "bg-amber-500/10 border-amber-400/20",
      };
    default:
      return {
        badge: "border-slate-500/30 bg-slate-500/15 text-slate-200",
        icon: "text-slate-300",
        dot: "bg-slate-400",
        glow: "",
        bar: "bg-slate-400",
        accentBorder: "border-l-slate-400",
        softBg: "bg-slate-500/10 border-slate-500/20",
      };
  }
}

export function SourceBadge({ sourceType }: { sourceType: string }) {
  const theme = getSourceTheme(sourceType);
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium tracking-wide ${theme.badge}`}
    >
      <SourceIcon sourceType={sourceType} className={`h-3 w-3 ${theme.icon}`} />
      <span>{formatSourceLabel(sourceType)}</span>
    </span>
  );
}
