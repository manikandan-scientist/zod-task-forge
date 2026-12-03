import { useEffect, useState, type FormEvent } from "react";
import { ArrowRight, Sparkles } from "lucide-react";
import { api } from "../api/client";
import type { PageId, RepositorySnapshot, TaskCore } from "../types/api";

const CATEGORIES = [
  "Bug Fixing",
  "Feature Implementation",
  "TypeScript Type Improvements",
  "Validation Logic",
  "API Behavior Changes",
  "Error Handling",
  "Refactoring",
  "Test Coverage Improvements",
];

export function TaskGeneratorPage({
  onNavigate,
  onTasksGenerated,
}: {
  onNavigate: (page: PageId) => void;
  onTasksGenerated: () => void;
}) {
  const [snapshots, setSnapshots] = useState<RepositorySnapshot[]>([]);
  const [snapshotId, setSnapshotId] = useState<number>(0);
  const [category, setCategory] = useState(CATEGORIES[0]);
  const [difficulty, setDifficulty] = useState<"easy" | "medium" | "hard">("medium");
  const [count, setCount] = useState(1);
  const [focusFile, setFocusFile] = useState("");
  const [guidance, setGuidance] = useState("");

  const [generating, setGenerating] = useState(false);
  const [created, setCreated] = useState<TaskCore[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.getSnapshots().then((list) => {
      setSnapshots(list);
      if (list.length > 0) setSnapshotId(list[0].id);
    });
  }, []);

  const selectedSnapshot = snapshots.find((s) => s.id === snapshotId) || null;
  const candidateFiles = (selectedSnapshot?.source_files || []).filter(
    (f) => f.export_count > 0
  );

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!snapshotId) {
      setError("Analyze a repository snapshot first.");
      return;
    }
    setGenerating(true);
    setError(null);
    setCreated([]);
    try {
      const res = await api.generateTasks({
        snapshot_id: snapshotId,
        category,
        difficulty,
        count,
        focus_file: focusFile || null,
        custom_guidance: guidance.trim() || null,
      });
      setCreated(res.tasks);
      onTasksGenerated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Task generation failed");
    } finally {
      setGenerating(false);
    }
  };

  if (snapshots.length === 0) {
    return (
      <div className="p-8 rounded-lg border border-slate-800 bg-[#111827] space-y-4">
        <h2 className="text-lg font-semibold text-white">No Repository Snapshot Available</h2>
        <p className="text-sm text-slate-400">
          Clone and analyze the Zod repository first so task generation is grounded in actual source files and AST symbols.
        </p>
        <button
          type="button"
          onClick={() => onNavigate("analyzer")}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-md text-xs font-semibold bg-blue-600 hover:bg-blue-500 text-white"
        >
          <span>Go to Repository Analyzer</span>
          <ArrowRight className="w-3.5 h-3.5" />
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-8">
      <div className="border-b border-slate-800 pb-5">
        <h2 className="text-xl font-bold text-white">Repository-Aware Coding Task Generator</h2>
        <p className="text-sm text-slate-400 mt-1">
          Synthesize concrete, reproducible Zod tasks grounded in AST-verified modules and pinned commit SHAs.
        </p>
      </div>

      {error && (
        <div className="p-4 rounded-md border border-rose-900/60 bg-rose-950/30 text-sm text-rose-300">
          {error}
        </div>
      )}

      <form
        onSubmit={handleSubmit}
        className="p-6 rounded-lg border border-slate-800 bg-[#111827] space-y-5"
      >
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <label className="space-y-1.5 text-xs">
            <span className="text-slate-400 block">AST Snapshot & Baseline Commit</span>
            <select
              value={snapshotId}
              onChange={(e) => setSnapshotId(Number(e.target.value))}
              className="w-full px-3 py-2 rounded-md border border-slate-700 bg-[#0A0E17] text-slate-100 font-mono text-xs"
            >
              {snapshots.map((s) => (
                <option key={s.id} value={s.id}>
                  #{s.id} · {s.commit_sha.slice(0, 12)} · {s.ts_file_count} TS files · {s.symbol_count} symbols
                </option>
              ))}
            </select>
          </label>

          <label className="space-y-1.5 text-xs">
            <span className="text-slate-400 block">Task Category</span>
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="w-full px-3 py-2 rounded-md border border-slate-700 bg-[#0A0E17] text-slate-100 text-xs"
            >
              {CATEGORIES.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </label>

          <label className="space-y-1.5 text-xs">
            <span className="text-slate-400 block">Difficulty Classification</span>
            <select
              value={difficulty}
              onChange={(e) => setDifficulty(e.target.value as "easy" | "medium" | "hard")}
              className="w-full px-3 py-2 rounded-md border border-slate-700 bg-[#0A0E17] text-slate-100 text-xs"
            >
              <option value="easy">easy</option>
              <option value="medium">medium</option>
              <option value="hard">hard</option>
            </select>
          </label>

          <label className="space-y-1.5 text-xs">
            <span className="text-slate-400 block">Task Batch Size (1–5)</span>
            <input
              type="number"
              min={1}
              max={5}
              value={count}
              onChange={(e) => setCount(Math.max(1, Math.min(5, Number(e.target.value) || 1)))}
              className="w-full px-3 py-2 rounded-md border border-slate-700 bg-[#0A0E17] text-slate-100 font-mono text-xs"
            />
          </label>
        </div>

        <label className="space-y-1.5 text-xs block">
          <span className="text-slate-400 block">Focus Source File (optional — grounded in snapshot)</span>
          <select
            value={focusFile}
            onChange={(e) => setFocusFile(e.target.value)}
            className="w-full px-3 py-2 rounded-md border border-slate-700 bg-[#0A0E17] text-slate-100 font-mono text-xs"
          >
            <option value="">Automatic selection from Zod core modules</option>
            {candidateFiles.map((f) => (
              <option key={f.path} value={f.path}>
                {f.path} ({f.export_count} exports, {f.lines} lines)
              </option>
            ))}
          </select>
        </label>

        <label className="space-y-1.5 text-xs block">
          <span className="text-slate-400 block">Engineering Guidance (optional)</span>
          <textarea
            rows={3}
            value={guidance}
            onChange={(e) => setGuidance(e.target.value)}
            placeholder="Optional constraint, e.g. focus on safeParse error formatting or strict object validation edge cases..."
            className="w-full px-3 py-2 rounded-md border border-slate-700 bg-[#0A0E17] text-slate-100 text-xs"
          />
        </label>

        <div className="flex justify-end">
          <button
            type="submit"
            disabled={generating}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-md text-xs font-semibold bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white"
          >
            <Sparkles className="w-3.5 h-3.5" />
            <span>{generating ? "Generating Grounded Tasks..." : "Generate Coding Task(s)"}</span>
          </button>
        </div>
      </form>

      {created.length > 0 && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white">Newly Generated Tasks</h3>
            <button
              type="button"
              onClick={() => onNavigate("tasks")}
              className="text-xs font-medium text-blue-400 hover:text-blue-300"
            >
              Inspect in Generated Tasks
            </button>
          </div>
          {created.map((t) => (
            <div
              key={t.task_id}
              className="p-5 rounded-lg border border-slate-800 bg-[#111827] space-y-2"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h4 className="text-base font-semibold text-white">{t.title}</h4>
                <span className="text-xs font-mono text-slate-400">{t.task_id}</span>
              </div>
              <p className="text-xs text-slate-400">
                {t.category} · {t.difficulty} · Baseline{" "}
                <span className="font-mono">{t.baseline_commit_sha.slice(0, 10)}</span> · Grounding{" "}
                {t.grounding_verified ? "Verified" : "Partial"}
              </p>
              <p className="text-sm text-slate-300 leading-relaxed">{t.problem_description}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
