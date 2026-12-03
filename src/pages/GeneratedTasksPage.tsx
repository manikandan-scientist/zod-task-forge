import { useEffect, useState } from "react";
import { Box, CheckSquare, Download, FileCode2, FlaskConical } from "lucide-react";
import { api } from "../api/client";
import { StatusText } from "../components/StatusText";
import type { TaskBundle } from "../types/api";

export function GeneratedTasksPage({ onTasksUpdated }: { onTasksUpdated: () => void }) {
  const [bundles, setBundles] = useState<TaskBundle[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [categoryFilter, setCategoryFilter] = useState<string>("all");
  const [busyTask, setBusyTask] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      const list = await api.getTasks();
      setBundles(list);
      if (list.length > 0 && !selectedId) {
        setSelectedId(list[0].task.task_id);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load tasks");
    }
  };

  useEffect(() => {
    load();
  }, []);

  const categories = Array.from(new Set(bundles.map((b) => b.task.category)));
  const filtered = bundles.filter(
    (b) => categoryFilter === "all" || b.task.category === categoryFilter
  );
  const active =
    filtered.find((b) => b.task.task_id === selectedId) || filtered[0] || null;

  const runStage = async (
    taskId: string,
    stage: "solution" | "tests" | "harbor" | "validate"
  ) => {
    setBusyTask(`${taskId}:${stage}`);
    setError(null);
    setMessage(null);
    try {
      if (stage === "solution") {
        await api.createReferenceSolution(taskId);
        setMessage(`Reference solution created in isolated Git worktree for ${taskId}.`);
      } else if (stage === "tests") {
        const res = await api.runTaskTests(taskId);
        setMessage(
          `Vitest completed for ${taskId}: baseline_exit=${res.baseline_exit_code}, reference_exit=${res.reference_exit_code}, regression_exit=${res.regression_exit_code}.`
        );
      } else if (stage === "harbor") {
        const pkg = await api.createHarborPackage({
          task_id: taskId,
          verifier_mode: "separate",
          author_name: "ZOD TASKFORGE AI",
          author_email: "taskforge@example.com",
        });
        setMessage(
          `Harbor v${pkg.harbor_version} package generated (${pkg.lint_passed ? "lint passed" : `${pkg.lint_findings.length} lint findings`}).`
        );
      } else if (stage === "validate") {
        const rep = await api.validateTask(taskId);
        setMessage(`Validation finished: ${rep.status} (${rep.overall_quality_score}/100).`);
      }
      await load();
      onTasksUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Operation failed");
    } finally {
      setBusyTask(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-5">
        <div>
          <h2 className="text-xl font-bold text-white">Generated Tasks</h2>
          <p className="text-sm text-slate-400 mt-1">
            Inspect repository-grounded coding tasks and drive reference solution, testing, Harbor packaging, and validation stages.
          </p>
        </div>

        {categories.length > 0 && (
          <select
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="px-3 py-2 rounded-md border border-slate-700 bg-[#111827] text-xs text-slate-200"
          >
            <option value="all">All Categories ({bundles.length})</option>
            {categories.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        )}
      </div>

      {error && (
        <div className="p-4 rounded-md border border-rose-900/60 bg-rose-950/30 text-sm text-rose-300">
          {error}
        </div>
      )}
      {message && (
        <div className="p-4 rounded-md border border-emerald-900/60 bg-emerald-950/20 text-sm text-emerald-300">
          {message}
        </div>
      )}

      {bundles.length === 0 ? (
        <div className="p-8 rounded-lg border border-slate-800 bg-[#111827] text-sm text-slate-400">
          No coding tasks have been generated yet. Use Task Generator after analyzing the repository.
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          <div className="lg:col-span-5 border border-slate-800 rounded-lg bg-[#111827] divide-y divide-slate-800/80 max-h-[720px] overflow-y-auto">
            {filtered.map((b) => {
              const isSelected = active?.task.task_id === b.task.task_id;
              return (
                <button
                  key={b.task.task_id}
                  type="button"
                  onClick={() => setSelectedId(b.task.task_id)}
                  className={`w-full text-left p-4 transition-colors space-y-1.5 ${
                    isSelected ? "bg-slate-800/80" : "hover:bg-slate-800/40"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-mono text-slate-400 truncate">
                      {b.task.task_id}
                    </span>
                    <StatusText status={b.task.status} />
                  </div>
                  <p className="text-sm font-semibold text-white">{b.task.title}</p>
                  <p className="text-xs text-slate-400">
                    {b.task.category} · {b.task.difficulty} · {b.task.relevant_files.length} file(s)
                  </p>
                </button>
              );
            })}
          </div>

          {active && (
            <div className="lg:col-span-7 p-6 rounded-lg border border-slate-800 bg-[#111827] space-y-6">
              <div className="space-y-2 border-b border-slate-800 pb-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <h3 className="text-lg font-bold text-white">{active.task.title}</h3>
                  <StatusText status={active.task.status} />
                </div>
                <p className="text-xs text-slate-400 font-mono">
                  {active.task.task_id} · {active.task.repository_name} @{" "}
                  {active.task.baseline_commit_sha.slice(0, 12)} · {active.task.category} ·{" "}
                  {active.task.difficulty}
                </p>
              </div>

              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={busyTask !== null}
                  onClick={() => runStage(active.task.task_id, "solution")}
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-md text-xs font-semibold bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white"
                >
                  <FileCode2 className="w-3.5 h-3.5" />
                  <span>
                    {busyTask === `${active.task.task_id}:solution`
                      ? "Building Solution..."
                      : "Create Reference Solution"}
                  </span>
                </button>
                <button
                  type="button"
                  disabled={busyTask !== null}
                  onClick={() => runStage(active.task.task_id, "tests")}
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-md text-xs font-medium border border-slate-700 hover:bg-slate-800 disabled:opacity-50 text-slate-200"
                >
                  <FlaskConical className="w-3.5 h-3.5" />
                  <span>
                    {busyTask === `${active.task.task_id}:tests`
                      ? "Running Vitest..."
                      : "Generate & Run Tests"}
                  </span>
                </button>
                <button
                  type="button"
                  disabled={busyTask !== null}
                  onClick={() => runStage(active.task.task_id, "harbor")}
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-md text-xs font-medium border border-slate-700 hover:bg-slate-800 disabled:opacity-50 text-slate-200"
                >
                  <Box className="w-3.5 h-3.5" />
                  <span>
                    {busyTask === `${active.task.task_id}:harbor`
                      ? "Packaging..."
                      : "Package Harbor v0.25"}
                  </span>
                </button>
                <button
                  type="button"
                  disabled={busyTask !== null}
                  onClick={() => runStage(active.task.task_id, "validate")}
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-md text-xs font-medium border border-slate-700 hover:bg-slate-800 disabled:opacity-50 text-slate-200"
                >
                  <CheckSquare className="w-3.5 h-3.5" />
                  <span>
                    {busyTask === `${active.task.task_id}:validate`
                      ? "Validating..."
                      : "Validate Quality"}
                  </span>
                </button>
                <a
                  href={`/api/exports/task/${encodeURIComponent(active.task.task_id)}`}
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-md text-xs font-medium border border-slate-700 hover:bg-slate-800 text-slate-200"
                >
                  <Download className="w-3.5 h-3.5" />
                  <span>Export JSON</span>
                </a>
              </div>

              <div className="space-y-2">
                <h4 className="text-xs font-semibold text-slate-300">Problem Description</h4>
                <p className="text-sm text-slate-300 leading-relaxed whitespace-pre-wrap">
                  {active.task.problem_description}
                </p>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2 border-t border-slate-800">
                <div className="space-y-1.5">
                  <h4 className="text-xs font-semibold text-slate-300">Verified Source Files</h4>
                  <ul className="space-y-1 font-mono text-xs text-slate-400">
                    {active.task.relevant_files.map((f) => (
                      <li key={f}>{f}</li>
                    ))}
                  </ul>
                </div>
                <div className="space-y-1.5">
                  <h4 className="text-xs font-semibold text-slate-300">Target Symbols</h4>
                  <p className="font-mono text-xs text-slate-400">
                    {active.task.target_symbols.join(" · ")}
                  </p>
                </div>
              </div>

              <div className="space-y-2 pt-2 border-t border-slate-800">
                <h4 className="text-xs font-semibold text-slate-300">Implementation Requirements</h4>
                <ul className="list-disc pl-5 space-y-1 text-xs text-slate-300">
                  {active.task.implementation_requirements.map((r, i) => (
                    <li key={i}>{r}</li>
                  ))}
                </ul>
              </div>

              <div className="space-y-2 pt-2 border-t border-slate-800">
                <h4 className="text-xs font-semibold text-slate-300">Acceptance Criteria</h4>
                <ul className="list-disc pl-5 space-y-1 text-xs text-slate-300">
                  {active.task.acceptance_criteria.map((c, i) => (
                    <li key={i}>{c}</li>
                  ))}
                </ul>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
