import { FileText, KanbanSquare, MessageSquare } from "lucide-react";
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
      return <FileText className={className} aria-hidden="true" />;
    case "teams":
      return <MessageSquare className={className} aria-hidden="true" />;
    case "jira":
      return <KanbanSquare className={className} aria-hidden="true" />;
    default:
      return <FileText className={className} aria-hidden="true" />;
  }
}

const SOURCE_STYLES: Record<string, { badge: string; icon: string }> = {
  github: {
    badge: "border-sky-500/30 bg-sky-500/10 text-sky-200",
    icon: "text-sky-400",
  },
  teams: {
    badge: "border-indigo-500/30 bg-indigo-500/10 text-indigo-200",
    icon: "text-indigo-400",
  },
  jira: {
    badge: "border-amber-500/30 bg-amber-500/10 text-amber-200",
    icon: "text-amber-400",
  },
};

export function SourceBadge({ sourceType }: { sourceType: string }) {
  const style = SOURCE_STYLES[sourceType] ?? {
    badge: "border-slate-700 bg-slate-800/80 text-slate-200",
    icon: "text-slate-400",
  };

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${style.badge}`}
    >
      <SourceIcon sourceType={sourceType} className={`h-3.5 w-3.5 ${style.icon}`} />
      <span>{formatSourceLabel(sourceType)}</span>
    </span>
  );
}
