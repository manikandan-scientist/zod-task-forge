import { useEffect, useState } from "react";
import { CheckSquare, Download } from "lucide-react";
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
import type { TaskBundle, ValidationReportRecord } from "../types/api";

export function QualityReportsPage({ onUpdated }: { onUpdated: () => void }) {
  const [reports, setReports] = useState<ValidationReportRecord[]>([]);
  const [methodology, setMethodology] =
    useState<ValidationReportRecord["scoring_methodology"]>();
  const [tasks, setTasks] = useState<TaskBundle[]>([]);
  const [selectedTaskId, setSelectedTaskId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      const [qr, taskList] = await Promise.all([api.getQualityReports(), api.getTasks()]);
      setReports(qr.reports);
      setMethodology(qr.methodology);
      setTasks(taskList);
      if (taskList.length > 0 && !selectedTaskId) {
        setSelectedTaskId(taskList[0].task.task_id);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load quality reports");
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleValidate = async () => {
    if (!selectedTaskId) return;
    setBusy(true);
    setError(null);
    try {
      await api.validateTask(selectedTaskId);
      await load();
      onUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Validation failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-slate-800 pb-5">
        <div>
          <h2 className="text-xl font-bold text-white">Task Validation & Quality Reports</h2>
          <p className="text-sm text-slate-400 mt-1">
            12-point automated validation status and deterministic rule-based quality scoring computed strictly from observed evidence.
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
              onClick={handleValidate}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-md text-xs font-semibold bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white whitespace-nowrap"
            >
              <CheckSquare className="w-3.5 h-3.5" />
              <span>{busy ? "Validating..." : "Run Validation"}</span>
            </button>
          </div>
        )}
      </div>

      {error && (
        <div className="p-4 rounded-md border border-rose-900/60 bg-rose-950/30 text-sm text-rose-300">
          {error}
        </div>
      )}

      {methodology && (
        <div className="p-6 rounded-lg border border-slate-800 bg-[#111827] space-y-4">
          <h3 className="text-sm font-semibold text-white">Scoring Methodology</h3>
          <p className="text-xs text-slate-400 leading-relaxed">{methodology.description}</p>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {Object.entries(methodology.weights).map(([dim, weight]) => (
              <div key={dim} className="p-3 rounded-md border border-slate-800 bg-[#0A0E17] space-y-1">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-mono text-slate-200">{dim}</span>
                  <span className="font-mono tabular-nums text-blue-400">
                    {Math.round(weight * 100)}%
                  </span>
                </div>
                <p className="text-[11px] text-slate-400">{methodology.rules[dim]}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {reports.length === 0 ? (
        <div className="p-8 rounded-lg border border-slate-800 bg-[#111827] text-sm text-slate-400">
          No validation reports generated yet. Run validation on a generated task above.
        </div>
      ) : (
        <div className="space-y-6">
          {reports.map((rep) => {
            const chartData = Object.entries(rep.quality_dimensions || {}).map(
              ([dimension, score]) => ({
                dimension: dimension.replace(/_/g, " "),
                score,
              })
            );
            return (
              <div
                key={rep.id || rep.task_id}
                className="p-6 rounded-lg border border-slate-800 bg-[#111827] space-y-5"
              >
                <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-3">
                  <div className="space-y-1">
                    <h3 className="text-base font-semibold text-white">
                      {rep.task_title || rep.task_id}
                    </h3>
                    <p className="text-xs font-mono text-slate-400">
                      {rep.passed_checks}/{rep.total_checks} checks passed · Quality Score{" "}
                      <span className="text-white font-semibold tabular-nums">
                        {rep.overall_quality_score}/100
                      </span>
                    </p>
                  </div>
                  <div className="flex items-center gap-3">
                    <StatusText status={rep.status} />
                    {rep.task_id && (
                      <a
                        href={`/api/exports/validation/${encodeURIComponent(rep.task_id)}`}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium border border-slate-700 hover:bg-slate-800 text-slate-200"
                      >
                        <Download className="w-3.5 h-3.5" />
                        <span>Export Report</span>
                      </a>
                    )}
                  </div>
                </div>

                <p className="text-xs text-slate-300">{rep.summary}</p>

                <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                  <div className="h-64">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={chartData} layout="vertical" margin={{ left: 40 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                        <XAxis type="number" domain={[0, 100]} stroke="#94A3B8" fontSize={11} />
                        <YAxis dataKey="dimension" type="category" width={130} stroke="#94A3B8" fontSize={11} />
                        <Tooltip
                          contentStyle={{
                            backgroundColor: "#0F172A",
                            border: "1px solid #334155",
                            fontSize: "12px",
                          }}
                        />
                        <Bar dataKey="score" fill="#3B82F6" radius={[0, 4, 4, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>

                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-slate-800 text-slate-400">
                          <th className="py-2 pr-3 font-medium">Check</th>
                          <th className="py-2 pr-3 font-medium">Result</th>
                          <th className="py-2 font-medium">Evidence</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/70">
                        {rep.checks.map((c) => (
                          <tr key={c.name}>
                            <td className="py-2 pr-3 font-mono text-slate-200">{c.name}</td>
                            <td className="py-2 pr-3">
                              <StatusText status={c.passed ? "PASSED" : "FAILED"} />
                            </td>
                            <td className="py-2 font-mono text-slate-400">{c.detail}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
