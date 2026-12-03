import { useEffect, useState } from "react";
import { ArrowRight, RefreshCw } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../api/client";
import { StatusText } from "../components/StatusText";
import type { DashboardOverview, PageId } from "../types/api";

interface OverviewPageProps {
  onNavigate: (page: PageId) => void;
  onRefreshParent: () => void;
}

export function OverviewPage({ onNavigate, onRefreshParent }: OverviewPageProps) {
  const [data, setData] = useState<DashboardOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getOverview();
      setData(res);
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Failed to load overview";
      if (msg.includes("503") || msg.includes("starting")) {
        await new Promise((r) => setTimeout(r, 1500));
        try {
          setData(await api.getOverview());
          return;
        } catch (retryErr) {
          setError(retryErr instanceof Error ? retryErr.message : msg);
          return;
        }
      }
      setError(msg);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  if (loading && !data) {
    return (
      <div className="space-y-6">
        <div className="h-24 rounded-lg border border-slate-800 bg-[#111827] animate-pulse" />
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="h-28 rounded-lg border border-slate-800 bg-[#111827] animate-pulse" />
          ))}
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-6 rounded-lg border border-rose-900/60 bg-rose-950/20 text-rose-300 space-y-3">
        <p className="font-semibold">Unable to reach FastAPI backend</p>
        <p className="text-sm text-rose-200/80">{error}</p>
        <button
          type="button"
          onClick={load}
          className="px-4 py-2 rounded-md text-xs font-semibold bg-rose-600 hover:bg-rose-500 text-white"
        >
          Retry Connection
        </button>
      </div>
    );
  }

  if (!data) return null;

  const { counts, capabilities, active_repository, latest_snapshot } = data;
  const isDatabaseEmpty = counts.repositories === 0 && counts.tasks === 0;

  return (
    <div className="space-y-8">
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 border-b border-slate-800 pb-6">
        <div className="space-y-2 max-w-3xl">
          <h2 className="text-2xl font-bold tracking-tight text-white">
            Automated Coding Task Factory
          </h2>
          <p className="text-sm text-slate-400 leading-relaxed">
            Clone and AST-analyze <span className="font-mono text-slate-200">colinhacks/zod</span> at a verified commit SHA, synthesize grounded engineering tasks, build isolated Git worktree solutions, verify baseline vs. reference Vitest runs, and package for Harbor v0.25.0.
          </p>
        </div>

        <button
          type="button"
          onClick={() => {
            load();
            onRefreshParent();
          }}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-md text-xs font-medium border border-slate-700 bg-[#111827] hover:bg-slate-800 text-slate-200 whitespace-nowrap shrink-0"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          <span>Refresh Telemetry</span>
        </button>
      </div>

      {/* Environment Readiness Row (real server capability checks) */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
        <div className="p-4 rounded-lg border border-slate-800 bg-[#111827] space-y-1">
          <p className="text-xs text-slate-400">Git & Node.js</p>
          <p className="text-sm font-semibold text-white">
            {capabilities.git_available && capabilities.node_available ? "Available" : "Missing"}
          </p>
          <p className="text-xs text-slate-500 font-mono">
            bun={capabilities.bun_available ? "yes" : "no"} · npm={capabilities.npm_available ? "yes" : "no"}
          </p>
        </div>
        <div className="p-4 rounded-lg border border-slate-800 bg-[#111827] space-y-1">
          <p className="text-xs text-slate-400">Harbor CLI</p>
          <p className="text-sm font-semibold text-white font-mono">
            {capabilities.harbor_cli_available ? `v${capabilities.harbor_version}` : "Not installed"}
          </p>
          <p className="text-xs text-slate-500">Task lint & packaging</p>
        </div>
        <div className="p-4 rounded-lg border border-slate-800 bg-[#111827] space-y-1">
          <p className="text-xs text-slate-400">Docker Daemon</p>
          <p className={`text-sm font-semibold ${capabilities.docker_available ? "text-emerald-400" : "text-amber-400"}`}>
            {capabilities.docker_available ? "Connected" : "Unavailable"}
          </p>
          <p className="text-xs text-slate-500">
            {capabilities.docker_available ? "Live container runs ready" : "Sandbox reports unverified"}
          </p>
        </div>
        <div className="p-4 rounded-lg border border-slate-800 bg-[#111827] space-y-1">
          <p className="text-xs text-slate-400">Gemini Generation</p>
          <p className={`text-sm font-semibold ${capabilities.gemini_configured ? "text-emerald-400" : "text-amber-400"}`}>
            {capabilities.gemini_configured ? "Configured" : "Key Not Set"}
          </p>
          <p className="text-xs text-slate-500 font-mono truncate">{capabilities.gemini_model}</p>
        </div>
        <div className="p-4 rounded-lg border border-slate-800 bg-[#111827] space-y-1">
          <p className="text-xs text-slate-400">Pinned Baseline</p>
          <p className="text-sm font-semibold text-white font-mono truncate">
            {active_repository?.baseline_commit_sha
              ? active_repository.baseline_commit_sha.slice(0, 10)
              : "None"}
          </p>
          <p className="text-xs text-slate-500 truncate">
            {active_repository ? active_repository.name : "Clone repository first"}
          </p>
        </div>
      </div>

      {isDatabaseEmpty ? (
        <div className="p-8 rounded-lg border border-slate-800 bg-[#111827] space-y-4">
          <h3 className="text-lg font-semibold text-white">Empty Database — Start the Pipeline</h3>
          <p className="text-sm text-slate-400 max-w-2xl">
            No pre-populated or mock records exist. Clone the official <span className="font-mono text-slate-200">colinhacks/zod</span> repository, verify a baseline commit SHA, and run TypeScript AST extraction to begin generating validated tasks.
          </p>
          <button
            type="button"
            onClick={() => onNavigate("analyzer")}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-md text-xs font-semibold bg-blue-600 hover:bg-blue-500 text-white"
          >
            <span>Open Repository Analyzer</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>
      ) : (
        <>
          {/* Live Persisted Pipeline KPIs */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div className="p-5 rounded-lg border border-slate-800 bg-[#111827] space-y-1">
              <p className="text-xs text-slate-400">Generated Tasks</p>
              <p className="text-2xl font-bold text-white tabular-nums">{counts.tasks}</p>
              <p className="text-xs text-slate-500 tabular-nums">
                {counts.reference_solutions} reference solutions
              </p>
            </div>
            <div className="p-5 rounded-lg border border-slate-800 bg-[#111827] space-y-1">
              <p className="text-xs text-slate-400">Verified Tests Passed</p>
              <p className="text-2xl font-bold text-white tabular-nums">
                {counts.tests_passed} / {counts.test_runs}
              </p>
              <p className="text-xs text-slate-500">Baseline vs reference Vitest</p>
            </div>
            <div className="p-5 rounded-lg border border-slate-800 bg-[#111827] space-y-1">
              <p className="text-xs text-slate-400">Harbor Lint Passed</p>
              <p className="text-2xl font-bold text-white tabular-nums">
                {counts.harbor_lint_passed} / {counts.harbor_packages}
              </p>
              <p className="text-xs text-slate-500">Harbor v0.25.0 spec</p>
            </div>
            <div className="p-5 rounded-lg border border-slate-800 bg-[#111827] space-y-1">
              <p className="text-xs text-slate-400">Mean Quality Score</p>
              <p className="text-2xl font-bold text-white tabular-nums">
                {counts.average_quality_score !== null ? `${counts.average_quality_score}` : "—"}
              </p>
              <p className="text-xs text-slate-500 tabular-nums">
                {counts.validation_passed} passed · {counts.validation_needs_review} review · {counts.validation_failed} failed
              </p>
            </div>
          </div>

          {latest_snapshot && (
            <div className="p-5 rounded-lg border border-slate-800 bg-[#111827] flex flex-wrap items-center justify-between gap-4">
              <div className="space-y-1">
                <p className="text-xs text-slate-400">Latest Repository AST Snapshot</p>
                <p className="text-sm font-medium text-white">
                  Commit <span className="font-mono">{latest_snapshot.commit_sha}</span>
                  {" · "}
                  <span className="tabular-nums">{latest_snapshot.ts_file_count} TypeScript files</span>
                  {" · "}
                  <span className="tabular-nums">{latest_snapshot.symbol_count} exported symbols</span>
                  {" · "}
                  <span className="tabular-nums">{latest_snapshot.test_file_count} test files</span>
                </p>
              </div>
              <button
                type="button"
                onClick={() => onNavigate("generator")}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-md text-xs font-semibold bg-blue-600 hover:bg-blue-500 text-white"
              >
                <span>Generate Tasks</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
          )}

          {data.category_breakdown.length > 0 && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="p-5 rounded-lg border border-slate-800 bg-[#111827] space-y-4">
                <h3 className="text-sm font-semibold text-white">Tasks by Category</h3>
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={data.category_breakdown}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                      <XAxis dataKey="category" stroke="#94A3B8" fontSize={11} />
                      <YAxis allowDecimals={false} stroke="#94A3B8" fontSize={11} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "#0F172A",
                          border: "1px solid #334155",
                          fontSize: "12px",
                        }}
                      />
                      <Bar dataKey="count" fill="#3B82F6" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="p-5 rounded-lg border border-slate-800 bg-[#111827] space-y-4">
                <h3 className="text-sm font-semibold text-white">Recent Pipeline Executions</h3>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-800 text-slate-400">
                        <th className="py-2 pr-3 font-medium">Stage</th>
                        <th className="py-2 pr-3 font-medium">Task</th>
                        <th className="py-2 pr-3 font-medium">Status</th>
                        <th className="py-2 text-right font-medium">Duration</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {data.recent_runs.map((run) => (
                        <tr key={run.id} className="hover:bg-slate-800/30">
                          <td className="py-2.5 pr-3 text-slate-200 font-medium">{run.stage}</td>
                          <td className="py-2.5 pr-3 font-mono text-slate-400 truncate max-w-[160px]">
                            {run.task_id || "—"}
                          </td>
                          <td className="py-2.5 pr-3">
                            <StatusText status={run.status} />
                          </td>
                          <td className="py-2.5 text-right font-mono tabular-nums text-slate-400">
                            {run.duration_ms} ms
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
