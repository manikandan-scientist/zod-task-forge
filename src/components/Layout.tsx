import type { ReactNode } from "react";
import {
  Activity,
  Award,
  Box,
  Download,
  FileCode2,
  FlaskConical,
  GitBranch,
  History,
  LayoutDashboard,
  ListChecks,
  Settings,
  Sparkles,
} from "lucide-react";
import type { PageId } from "../types/api";

interface NavItem {
  id: PageId;
  label: string;
  icon: typeof LayoutDashboard;
}

const NAV_ITEMS: NavItem[] = [
  { id: "overview", label: "Overview Dashboard", icon: LayoutDashboard },
  { id: "analyzer", label: "Repository Analyzer", icon: GitBranch },
  { id: "generator", label: "Task Generator", icon: Sparkles },
  { id: "tasks", label: "Generated Tasks", icon: ListChecks },
  { id: "solutions", label: "Reference Solutions", icon: FileCode2 },
  { id: "tests", label: "Test Validation", icon: FlaskConical },
  { id: "harbor", label: "Harbor Integration", icon: Box },
  { id: "history", label: "Execution History", icon: History },
  { id: "quality", label: "Quality Reports", icon: Award },
  { id: "settings", label: "Settings", icon: Settings },
];

interface LayoutProps {
  activePage: PageId;
  onNavigate: (page: PageId) => void;
  onExportCollection: () => void;
  exporting: boolean;
  repoBadge?: string | null;
  children: ReactNode;
}

export function Layout({
  activePage,
  onNavigate,
  onExportCollection,
  exporting,
  repoBadge,
  children,
}: LayoutProps) {
  const currentTitle = NAV_ITEMS.find((n) => n.id === activePage)?.label || "Overview";

  return (
    <div className="min-h-screen flex bg-[#0A0E17] text-slate-200">
      <aside className="w-64 shrink-0 border-r border-slate-800/90 bg-[#0D121F] flex flex-col">
        <div className="h-16 px-5 flex items-center border-b border-slate-800/90">
          <span className="text-base font-bold tracking-tight text-white whitespace-nowrap">
            ZOD TASKFORGE AI
          </span>
        </div>

        <nav className="flex-1 py-4 px-3 space-y-1 overflow-y-auto" aria-label="Primary navigation">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activePage === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => onNavigate(item.id)}
                className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-md text-sm font-medium transition-colors whitespace-nowrap text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 ${
                  active
                    ? "bg-slate-800/80 text-white"
                    : "text-slate-400 hover:text-slate-100 hover:bg-slate-800/40"
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span className="truncate">{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="p-4 border-t border-slate-800/90 text-xs text-slate-400 space-y-1">
          <div className="flex items-center gap-2 text-slate-300 font-medium">
            <Activity className="w-3.5 h-3.5 text-slate-400 shrink-0" />
            <span>Harbor v0.25.0 Target</span>
          </div>
          <p className="font-mono text-[11px] text-slate-500 truncate">
            {repoBadge || "No baseline pinned yet"}
          </p>
        </div>
      </aside>

      <div className="flex-1 min-w-0 flex flex-col">
        <header className="h-16 px-6 border-b border-slate-800/90 bg-[#0A0E17] flex items-center justify-between gap-8 shrink-0">
          <div className="flex items-center gap-2 text-sm min-w-0">
            <span className="text-slate-500 whitespace-nowrap">TaskForge</span>
            <span className="text-slate-600" aria-hidden="true">/</span>
            <h1 className="text-sm font-semibold text-white truncate">{currentTitle}</h1>
          </div>

          <button
            type="button"
            onClick={onExportCollection}
            disabled={exporting}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-md text-xs font-semibold bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white transition-colors whitespace-nowrap shrink-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-400"
          >
            <Download className="w-3.5 h-3.5 shrink-0" />
            <span>{exporting ? "Exporting..." : "Export Collection"}</span>
          </button>
        </header>

        <main className="flex-1 p-6 md:p-8 max-w-[1400px] w-full mx-auto space-y-8">
          {children}
        </main>
      </div>
    </div>
  );
}
