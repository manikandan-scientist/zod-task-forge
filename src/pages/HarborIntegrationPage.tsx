import { useEffect, useState } from "react";
import { Box, Download, Play } from "lucide-react";
import { api } from "../api/client";
import { StatusText } from "../components/StatusText";
import type { HarborPackageRecord, TaskBundle } from "../types/api";

export function HarborIntegrationPage({ onUpdated }: { onUpdated: () => void }) {
  const [packages, setPackages] = useState<HarborPackageRecord[]>([]);
  const [tasks, setTasks] = useState<TaskBundle[]>([]);
  const [selectedTaskId, setSelectedTaskId] = useState("");
  const [verifierMode, setVerifierMode] = useState<"separate" | "shared">("separate");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      const [pkgs, taskList] = await Promise.all([api.getHarborPackages(), api.getTasks()]);
      setPackages(pkgs);
      setTasks(taskList);
      if (taskList.length > 0 && !selectedTaskId) {
        setSelectedTaskId(taskList[0].task.task_id);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load Harbor packages");
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handlePackage = async () => {
    if (!selectedTaskId) return;
    setBusy("package");
    setError(null);
    try {
      await api.createHarborPackage({
        task_id: selectedTaskId,
        verifier_mode: verifierMode,
        author_name: "ZOD TASKFORGE AI",
        author_email: "taskforge@example.com",
      });
      await load();
      onUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Harbor packaging failed");
    } finally {
      setBusy(null);
    }
  };

  const handleExecute = async (taskId: string) => {
    setBusy(`exec:${taskId}`);
    setError(null);
    try {
      await api.executeHarborPackage({ task_id: taskId, agent: "oracle" });
      await load();
      onUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Harbor execution failed");
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-slate-800 pb-5">
        <div>
          <h2 className="text-xl font-bold text-white">Harbor v0.25.0 Integration</h2>
          <p className="text-sm text-slate-400 mt-1">
            Package tasks using Harbor v0.25.0 schema_version 1.4, validate with harbor lint --json, and run Dockerized oracle execution when Docker is available.
          </p>
        </div>

        {tasks.length > 0 && (
          <div className="flex flex-wrap items-center gap-2">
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
            <select
              value={verifierMode}
              onChange={(e) => setVerifierMode(e.target.value as "separate" | "shared")}
              className="px-3 py-2 rounded-md border border-slate-700 bg-[#111827] text-xs text-slate-200"
            >
              <option value="separate">verifier: separate</option>
              <option value="shared">verifier: shared</option>
            </select>
            <button
              type="button"
              disabled={busy !== null}
              onClick={handlePackage}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-md text-xs font-semibold bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white whitespace-nowrap"
            >
              <Box className="w-3.5 h-3.5" />
              <span>{busy === "package" ? "Packaging..." : "Generate Harbor Package"}</span>
            </button>
          </div>
        )}
      </div>

      {error && (
        <div className="p-4 rounded-md border border-rose-900/60 bg-rose-950/30 text-sm text-rose-300">
          {error}
        </div>
      )}

      {packages.length === 0 ? (
        <div className="p-8 rounded-lg border border-slate-800 bg-[#111827] text-sm text-slate-400">
          No Harbor task packages created yet. Select a generated task above to build and lint its Harbor v0.25.0 directory.
        </div>
      ) : (
        <div className="space-y-6">
          {packages.map((p) => (
            <div
              key={p.id || p.package_name}
              className="p-6 rounded-lg border border-slate-800 bg-[#111827] space-y-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-3">
                <div className="space-y-1">
                  <h3 className="text-base font-semibold text-white font-mono">
                    {p.package_name}
                  </h3>
                  <p className="text-xs text-slate-400 font-mono">
                    harbor v{p.harbor_version} · schema {p.schema_version} ·{" "}
                    {p.files_manifest.length} files · docker={p.docker_available ? "available" : "unavailable"}
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-3">
                  <StatusText status={p.lint_passed ? "PASSED" : "NEEDS_REVIEW"} />
                  <StatusText status={p.execution_status} />
                  {p.task_id && (
                    <>
                      <button
                        type="button"
                        disabled={busy !== null}
                        onClick={() => handleExecute(p.task_id!)}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium border border-slate-700 hover:bg-slate-800 text-slate-200"
                      >
                        <Play className="w-3.5 h-3.5" />
                        <span>
                          {busy === `exec:${p.task_id}` ? "Running Harbor..." : "Run Harbor Oracle"}
                        </span>
                      </button>
                      <a
                        href={`/api/exports/harbor/${encodeURIComponent(p.task_id)}`}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium border border-slate-700 hover:bg-slate-800 text-slate-200"
                      >
                        <Download className="w-3.5 h-3.5" />
                        <span>Export .tar.gz</span>
                      </a>
                    </>
                  )}
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="space-y-1.5">
                  <p className="text-xs font-semibold text-slate-300">Package Files Manifest</p>
                  <ul className="p-3 rounded-md border border-slate-800 bg-[#0A0E17] font-mono text-xs text-slate-400 space-y-1">
                    {p.files_manifest.map((f) => (
                      <li key={f}>{f}</li>
                    ))}
                  </ul>
                </div>

                <div className="space-y-1.5">
                  <p className="text-xs font-semibold text-slate-300">
                    Harbor Lint Findings ({p.lint_findings.length})
                  </p>
                  <div className="p-3 rounded-md border border-slate-800 bg-[#0A0E17] text-xs space-y-2">
                    {p.lint_findings.length === 0 ? (
                      <p className="text-emerald-400">0 lint findings reported by harbor lint --json.</p>
                    ) : (
                      p.lint_findings.map((f, idx) => (
                        <div key={idx} className="text-amber-300 font-mono">
                          [{f.rule}] {f.message}
                        </div>
                      ))
                    )}
                  </div>
                </div>
              </div>

              {p.task_toml && (
                <details className="border border-slate-800 rounded-md bg-[#0A0E17]">
                  <summary className="px-4 py-2.5 text-xs font-medium text-slate-300 cursor-pointer">
                    View task.toml (Harbor schema {p.schema_version})
                  </summary>
                  <pre className="p-4 border-t border-slate-800 text-xs font-mono text-slate-300 overflow-x-auto">
                    {p.task_toml}
                  </pre>
                </details>
              )}

              {p.execution_output && (
                <pre className="p-3 rounded-md border border-slate-800 bg-[#0A0E17] text-xs font-mono text-slate-400 overflow-x-auto">
                  {p.execution_output}
                </pre>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
