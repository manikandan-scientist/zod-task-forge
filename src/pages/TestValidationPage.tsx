import { useEffect, useState } from "react";
import { Download, FlaskConical } from "lucide-react";
import { api } from "../api/client";
import { StatusText } from "../components/StatusText";
import type { TaskBundle, TestResultRecord } from "../types/api";

export function TestValidationPage({ onUpdated }: { onUpdated: () => void }) {
  const [results, setResults] = useState<TestResultRecord[]>([]);
  const [tasks, setTasks] = useState<TaskBundle[]>([]);
  const [selectedTaskId, setSelectedTaskId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      const [tr, taskList] = await Promise.all([api.getTestResults(), api.getTasks()]);
      setResults(tr);
      setTasks(taskList);
      if (taskList.length > 0 && !selectedTaskId) {
        setSelectedTaskId(taskList[0].task.task_id);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load test runs");
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleRunTests = async () => {
    if (!selectedTaskId) return;
    setBusy(true);
    setError(null);
    try {
      await api.runTaskTests(selectedTaskId);
      await load();
      onUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Test execution failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-slate-800 pb-5">
        <div>
          <h2 className="text-xl font-bold text-white">Automated Test Generation & Validation</h2>
          <p className="text-sm text-slate-400 mt-1">
            Generate Vitest suites and execute them against both the baseline commit and the reference worktree alongside regression tests.
          </p>
        </div>

        {tasks.length > 0 && (
          <div className="flex items-center gap-2">
            <select
              value={selectedTaskId}
              onChange={(e) => setSelectedTaskId(e.target.value)}
              className="px-3 py-2 rounded-md border border-slate-700 bg-[#111827] text-xs font-mono text-slate-200"
            >
              {tasks.map((b) => (
                <option key={b.task.task_id} value={b.task.task_id}>
                  {b.task.task_id}
                </option>
              ))}
            </select>
            <button
              type="button"
              disabled={busy}
              onClick={handleRunTests}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-md text-xs font-semibold bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white whitespace-nowrap"
            >
              <FlaskConical className="w-3.5 h-3.5" />
              <span>{busy ? "Running Vitest..." : "Generate & Run Tests"}</span>
            </button>
          </div>
        )}
      </div>

      {error && (
        <div className="p-4 rounded-md border border-rose-900/60 bg-rose-950/30 text-sm text-rose-300">
          {error}
        </div>
      )}

      {results.length === 0 ? (
        <div className="p-8 rounded-lg border border-slate-800 bg-[#111827] text-sm text-slate-400">
          No automated Vitest executions recorded yet. Create a reference solution first, then run tests here.
        </div>
      ) : (
        <div className="space-y-6">
          {results.map((r) => (
            <div
              key={r.id || r.test_file_path}
              className="p-6 rounded-lg border border-slate-800 bg-[#111827] space-y-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-3">
                <div className="space-y-1">
                  <h3 className="text-base font-semibold text-white">
                    {r.task_title || r.task_id}
                  </h3>
                  <p className="text-xs font-mono text-slate-400">
                    {r.test_file_path} · duration {r.duration_ms} ms · regression suites:{" "}
                    {r.existing_test_files.join(", ") || "none"}
                  </p>
                </div>
                {r.task_id && (
                  <a
                    href={`/api/exports/tests/${encodeURIComponent(r.task_id)}`}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium border border-slate-700 hover:bg-slate-800 text-slate-200"
                  >
                    <Download className="w-3.5 h-3.5" />
                    <span>Export Test Report</span>
                  </a>
                )}
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div className="p-4 rounded-md border border-slate-800 bg-[#0A0E17] space-y-1">
                  <p className="text-xs text-slate-400">Baseline Run (Expected Fail)</p>
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-xs text-slate-300 tabular-nums">
                      exit={r.baseline_exit_code ?? "—"}
                    </span>
                    <StatusText
                      status={r.baseline_failed_as_expected ? "PASSED" : r.baseline_passed ? "NEEDS_REVIEW" : "FAILED"}
                    />
                  </div>
                </div>
                <div className="p-4 rounded-md border border-slate-800 bg-[#0A0E17] space-y-1">
                  <p className="text-xs text-slate-400">Reference Solution Run</p>
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-xs text-slate-300 tabular-nums">
                      exit={r.reference_exit_code ?? "—"}
                    </span>
                    <StatusText status={r.reference_passed ? "PASSED" : "FAILED"} />
                  </div>
                </div>
                <div className="p-4 rounded-md border border-slate-800 bg-[#0A0E17] space-y-1">
                  <p className="text-xs text-slate-400">Existing Regression Tests</p>
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-xs text-slate-300 tabular-nums">
                      exit={r.regression_exit_code ?? "—"}
                    </span>
                    <StatusText status={r.regression_passed ? "PASSED" : "FAILED"} />
                  </div>
                </div>
              </div>

              {r.test_code && (
                <details className="border border-slate-800 rounded-md bg-[#0A0E17]">
                  <summary className="px-4 py-2.5 text-xs font-medium text-slate-300 cursor-pointer">
                    Generated Vitest Source ({r.test_file_path})
                  </summary>
                  <pre className="p-4 border-t border-slate-800 text-xs font-mono text-slate-300 overflow-x-auto max-h-80">
                    {r.test_code}
                  </pre>
                </details>
              )}

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="space-y-1">
                  <p className="text-xs font-medium text-slate-400">Baseline Stdout / Stderr</p>
                  <pre className="p-3 rounded-md border border-slate-800 bg-[#0A0E17] text-[11px] font-mono text-slate-400 overflow-x-auto max-h-56">
                    {r.baseline_output || "(empty)"}
                  </pre>
                </div>
                <div className="space-y-1">
                  <p className="text-xs font-medium text-slate-400">Reference Solution Stdout / Stderr</p>
                  <pre className="p-3 rounded-md border border-slate-800 bg-[#0A0E17] text-[11px] font-mono text-slate-300 overflow-x-auto max-h-56">
                    {r.reference_output || "(empty)"}
                  </pre>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
