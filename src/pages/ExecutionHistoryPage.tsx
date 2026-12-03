import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { api } from "../api/client";
import { StatusText } from "../components/StatusText";
import type { ExecutionRunRecord } from "../types/api";

export function ExecutionHistoryPage() {
  const [runs, setRuns] = useState<ExecutionRunRecord[]>([]);
  const [stageFilter, setStageFilter] = useState("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      setRuns(await api.getExecutions());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load execution history");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const stages = Array.from(new Set(runs.map((r) => r.stage)));
  const filtered = runs.filter((r) => stageFilter === "all" || r.stage === stageFilter);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-5">
        <div>
          <h2 className="text-xl font-bold text-white">Execution History</h2>
          <p className="text-sm text-slate-400 mt-1">
            Persistent SQLite audit log of git clones, commit verifications, AST extractions, Vitest runs, Harbor lints, and validations.
          </p>
        </div>

        <div className="flex items-center gap-2">
          {stages.length > 0 && (
            <select
              value={stageFilter}
              onChange={(e) => setStageFilter(e.target.value)}
              className="px-3 py-2 rounded-md border border-slate-700 bg-[#111827] text-xs text-slate-200"
            >
              <option value="all">All Stages ({runs.length})</option>
              {stages.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          )}
          <button
            type="button"
            onClick={load}
            className="inline-flex items-center gap-2 px-3 py-2 rounded-md text-xs font-medium border border-slate-700 bg-[#111827] hover:bg-slate-800 text-slate-200"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {error && (
        <div className="p-4 rounded-md border border-rose-900/60 bg-rose-950/30 text-sm text-rose-300">
          {error}
        </div>
      )}

      {!loading && filtered.length === 0 ? (
        <div className="p-8 rounded-lg border border-slate-800 bg-[#111827] text-sm text-slate-400">
          No pipeline executions recorded yet.
        </div>
      ) : (
        <div className="space-y-3">
          {filtered.map((run) => (
            <div
              key={run.id}
              className="p-4 rounded-lg border border-slate-800 bg-[#111827] space-y-2"
            >
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div className="flex items-center gap-3">
                  <span className="text-sm font-semibold text-white">{run.stage}</span>
                  <span className="text-xs font-mono text-slate-400">
                    {run.task_id || "global"}
                  </span>
                </div>
                <div className="flex items-center gap-4 text-xs">
                  <StatusText status={run.status} />
                  <span className="font-mono tabular-nums text-slate-400">
                    exit={run.exit_code ?? "—"} · {run.duration_ms} ms
                  </span>
                </div>
              </div>
              <p className="text-xs font-mono text-slate-400 truncate">{run.command}</p>
              {run.output_log && (
                <details className="border border-slate-800 rounded bg-[#0A0E17]">
                  <summary className="px-3 py-1.5 text-xs text-slate-400 cursor-pointer">
                    Execution Output Log
                  </summary>
                  <pre className="p-3 border-t border-slate-800 text-[11px] font-mono text-slate-300 overflow-x-auto max-h-60">
                    {run.output_log}
                  </pre>
                </details>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
