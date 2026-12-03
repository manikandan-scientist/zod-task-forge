import { useEffect, useState } from "react";
import { FileCode2 } from "lucide-react";
import { api } from "../api/client";
import { StatusText } from "../components/StatusText";
import type { ReferenceSolutionRecord, TaskBundle } from "../types/api";

export function ReferenceSolutionsPage({ onUpdated }: { onUpdated: () => void }) {
  const [solutions, setSolutions] = useState<ReferenceSolutionRecord[]>([]);
  const [tasks, setTasks] = useState<TaskBundle[]>([]);
  const [selectedTaskId, setSelectedTaskId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      const [solList, taskList] = await Promise.all([api.getSolutions(), api.getTasks()]);
      setSolutions(solList);
      setTasks(taskList);
      if (taskList.length > 0 && !selectedTaskId) {
        setSelectedTaskId(taskList[0].task.task_id);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load solutions");
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleCreate = async () => {
    if (!selectedTaskId) return;
    setBusy(true);
    setError(null);
    try {
      await api.createReferenceSolution(selectedTaskId);
      await load();
      onUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to build reference solution");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-slate-800 pb-5">
        <div>
          <h2 className="text-xl font-bold text-white">Independent Reference Solutions</h2>
          <p className="text-sm text-slate-400 mt-1">
            Isolated Git worktree implementations preserving the pinned baseline repository and verified via git apply --check.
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
              onClick={handleCreate}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-md text-xs font-semibold bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white whitespace-nowrap"
            >
              <FileCode2 className="w-3.5 h-3.5" />
              <span>{busy ? "Building Worktree Solution..." : "Build Reference Solution"}</span>
            </button>
          </div>
        )}
      </div>

      {error && (
        <div className="p-4 rounded-md border border-rose-900/60 bg-rose-950/30 text-sm text-rose-300">
          {error}
        </div>
      )}

      {solutions.length === 0 ? (
        <div className="p-8 rounded-lg border border-slate-800 bg-[#111827] text-sm text-slate-400">
          No reference solutions have been built yet. Select a generated task above to synthesize an isolated worktree patch.
        </div>
      ) : (
        <div className="space-y-6">
          {solutions.map((s) => (
            <div
              key={s.id || s.patch_sha256}
              className="p-6 rounded-lg border border-slate-800 bg-[#111827] space-y-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-3">
                <div className="space-y-1">
                  <h3 className="text-base font-semibold text-white">
                    {s.task_title || s.task_id}
                  </h3>
                  <p className="text-xs font-mono text-slate-400">
                    branch {s.branch_name} · solution commit{" "}
                    {s.solution_commit_sha ? s.solution_commit_sha.slice(0, 12) : "uncommitted"} · patch{" "}
                    {s.patch_sha256.slice(0, 12)}
                  </p>
                </div>
                <div className="flex items-center gap-4">
                  <StatusText status={s.applies_cleanly ? "PASSED" : "FAILED"} />
                  <StatusText status={s.tests_passed ? "TESTS_PASSED" : "NEEDS_REVIEW"} />
                </div>
              </div>

              <p className="text-sm text-slate-300">{s.summary}</p>
              <p className="text-xs font-mono text-slate-400">
                Modified files: {s.modified_files.join(", ")}
              </p>

              <pre className="p-4 rounded-md border border-slate-800 bg-[#0A0E17] text-xs font-mono text-slate-300 overflow-x-auto max-h-80">
                {s.patch_diff}
              </pre>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
