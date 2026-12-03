import { useEffect, useState, type FormEvent } from "react";
import { GitBranch, Play, Search, ShieldCheck } from "lucide-react";
import { api } from "../api/client";
import { StatusText } from "../components/StatusText";
import type { RepositoryRecord, RepositorySnapshot } from "../types/api";

export function RepoAnalyzerPage({ onRepoChanged }: { onRepoChanged: () => void }) {
  const [repoUrl, setRepoUrl] = useState("https://github.com/colinhacks/zod");
  const [branch, setBranch] = useState("main");
  const [baselineSha, setBaselineSha] = useState("");
  const [installDeps, setInstallDeps] = useState(true);

  const [repos, setRepos] = useState<RepositoryRecord[]>([]);
  const [snapshots, setSnapshots] = useState<RepositorySnapshot[]>([]);
  const [activeSnapshot, setActiveSnapshot] = useState<RepositorySnapshot | null>(null);
  const [symbolFilter, setSymbolFilter] = useState("");
  const [commitInput, setCommitInput] = useState("");

  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      const [r, s] = await Promise.all([api.getRepositories(), api.getSnapshots()]);
      setRepos(r);
      setSnapshots(s);
      if (s.length > 0 && !activeSnapshot) {
        setActiveSnapshot(s[0]);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load repositories");
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleClone = async (e: FormEvent) => {
    e.preventDefault();
    setBusyAction("cloning");
    setError(null);
    setMessage(null);
    try {
      const repo = await api.cloneRepository({
        repo_url: repoUrl,
        branch,
        baseline_commit_sha: baselineSha.trim() || null,
        install_dependencies: installDeps,
      });
      setMessage(`Repository cloned at commit ${repo.baseline_commit_sha}.`);
      await load();
      onRepoChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Clone failed");
    } finally {
      setBusyAction(null);
    }
  };

  const handleVerifyCommit = async (repositoryId: number) => {
    if (!commitInput.trim()) {
      setError("Enter a 7-40 character commit SHA to verify.");
      return;
    }
    setBusyAction("verifying");
    setError(null);
    setMessage(null);
    try {
      const res = await api.verifyCommit({
        repository_id: repositoryId,
        commit_sha: commitInput.trim(),
      });
      if (!res.valid) {
        setError(res.error || "Commit SHA invalid.");
      } else {
        setMessage(`Verified & checked out commit ${res.commit_sha} (${res.message})`);
        await load();
        onRepoChanged();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Verification failed");
    } finally {
      setBusyAction(null);
    }
  };

  const handleAnalyze = async (repositoryId: number) => {
    setBusyAction("analyzing");
    setError(null);
    setMessage(null);
    try {
      const snap = await api.analyzeRepository({ repository_id: repositoryId });
      setActiveSnapshot(snap);
      setMessage(
        `Extracted ${snap.ts_file_count} TypeScript files, ${snap.symbol_count} exported symbols, and ${snap.test_file_count} test files.`
      );
      await load();
      onRepoChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Analysis failed");
    } finally {
      setBusyAction(null);
    }
  };

  const filteredSymbols = (activeSnapshot?.exported_symbols || []).filter((sym) => {
    if (!symbolFilter.trim()) return true;
    const q = symbolFilter.toLowerCase();
    return sym.name.toLowerCase().includes(q) || sym.file.toLowerCase().includes(q);
  });

  return (
    <div className="space-y-8">
      <div className="border-b border-slate-800 pb-5">
        <h2 className="text-xl font-bold text-white">Repository Analyzer & AST Extraction</h2>
        <p className="text-sm text-slate-400 mt-1">
          Clone the target GitHub repository, pin and verify an exact baseline commit SHA, and extract real TypeScript modules and exported symbols.
        </p>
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

      <form
        onSubmit={handleClone}
        className="p-6 rounded-lg border border-slate-800 bg-[#111827] space-y-5"
      >
        <h3 className="text-sm font-semibold text-white">Clone or Update Source Repository</h3>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <label className="space-y-1.5 text-xs">
            <span className="text-slate-400 block">GitHub Repository URL</span>
            <input
              type="text"
              value={repoUrl}
              onChange={(e) => setRepoUrl(e.target.value)}
              className="w-full px-3 py-2 rounded-md border border-slate-700 bg-[#0A0E17] text-slate-100 font-mono text-xs focus:outline-none focus:ring-2 focus:ring-blue-500"
              required
            />
          </label>
          <label className="space-y-1.5 text-xs">
            <span className="text-slate-400 block">Branch</span>
            <input
              type="text"
              value={branch}
              onChange={(e) => setBranch(e.target.value)}
              className="w-full px-3 py-2 rounded-md border border-slate-700 bg-[#0A0E17] text-slate-100 font-mono text-xs focus:outline-none focus:ring-2 focus:ring-blue-500"
              required
            />
          </label>
          <label className="space-y-1.5 text-xs">
            <span className="text-slate-400 block">Baseline Commit SHA (optional)</span>
            <input
              type="text"
              value={baselineSha}
              onChange={(e) => setBaselineSha(e.target.value)}
              placeholder="Leave blank for latest HEAD"
              className="w-full px-3 py-2 rounded-md border border-slate-700 bg-[#0A0E17] text-slate-100 font-mono text-xs focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </label>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-4">
          <label className="inline-flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={installDeps}
              onChange={(e) => setInstallDeps(e.target.checked)}
              className="rounded border-slate-700 bg-[#0A0E17]"
            />
            <span>Install Node dependencies (required for Vitest execution and TS Compiler AST)</span>
          </label>

          <button
            type="submit"
            disabled={busyAction !== null}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-md text-xs font-semibold bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white"
          >
            <GitBranch className="w-3.5 h-3.5" />
            <span>{busyAction === "cloning" ? "Cloning Repository..." : "Clone & Checkout Baseline"}</span>
          </button>
        </div>
      </form>

      {repos.length > 0 && (
        <div className="space-y-4">
          <h3 className="text-sm font-semibold text-white">Cloned Repositories</h3>
          <div className="space-y-3">
            {repos.map((r) => (
              <div
                key={r.id}
                className="p-5 rounded-lg border border-slate-800 bg-[#111827] space-y-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-4">
                  <div className="space-y-1">
                    <div className="flex items-center gap-3">
                      <span className="text-base font-semibold text-white">{r.name}</span>
                      <StatusText status={r.baseline_verified ? "PASSED" : "NEEDS_REVIEW"} />
                    </div>
                    <p className="text-xs text-slate-400 font-mono">
                      {r.repo_url} · SHA {r.baseline_commit_sha || "unpinned"} · {r.snapshot_count} snapshot(s)
                    </p>
                  </div>

                  <button
                    type="button"
                    disabled={busyAction !== null}
                    onClick={() => handleAnalyze(r.id)}
                    className="inline-flex items-center gap-2 px-4 py-2 rounded-md text-xs font-semibold bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white"
                  >
                    <Play className="w-3.5 h-3.5" />
                    <span>{busyAction === "analyzing" ? "Extracting AST..." : "Run AST Analysis"}</span>
                  </button>
                </div>

                <div className="flex flex-wrap items-center gap-3 pt-3 border-t border-slate-800/80">
                  <input
                    type="text"
                    value={commitInput}
                    onChange={(e) => setCommitInput(e.target.value)}
                    placeholder="Verify & switch baseline commit SHA..."
                    className="flex-1 min-w-[260px] px-3 py-2 rounded-md border border-slate-700 bg-[#0A0E17] text-xs font-mono text-slate-100"
                  />
                  <button
                    type="button"
                    disabled={busyAction !== null}
                    onClick={() => handleVerifyCommit(r.id)}
                    className="inline-flex items-center gap-2 px-4 py-2 rounded-md text-xs font-medium border border-slate-700 hover:bg-slate-800 text-slate-200"
                  >
                    <ShieldCheck className="w-3.5 h-3.5" />
                    <span>{busyAction === "verifying" ? "Verifying..." : "Verify & Pin Commit"}</span>
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {activeSnapshot && (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h3 className="text-sm font-semibold text-white">
                AST Snapshot #{activeSnapshot.id} ·{" "}
                <span className="font-mono text-slate-300">{activeSnapshot.commit_sha.slice(0, 12)}</span>
              </h3>
              <p className="text-xs text-slate-400 mt-0.5">
                {activeSnapshot.commit_author} · {activeSnapshot.commit_message} · Parser:{" "}
                <span className="font-mono text-slate-300">
                  {activeSnapshot.ts_compiler_available ? "TypeScript Compiler API" : "Structural TS Scanner"}
                </span>
              </p>
            </div>
            {snapshots.length > 1 && (
              <select
                value={activeSnapshot.id}
                onChange={(e) => {
                  const found = snapshots.find((s) => s.id === Number(e.target.value));
                  if (found) setActiveSnapshot(found);
                }}
                className="px-3 py-2 rounded-md border border-slate-700 bg-[#111827] text-xs text-slate-200 font-mono"
              >
                {snapshots.map((s) => (
                  <option key={s.id} value={s.id}>
                    Snapshot #{s.id} ({s.commit_sha.slice(0, 8)})
                  </option>
                ))}
              </select>
            )}
          </div>

          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div className="p-4 rounded-lg border border-slate-800 bg-[#111827]">
              <p className="text-xs text-slate-400">Total Tracked Files</p>
              <p className="text-xl font-bold text-white tabular-nums mt-1">{activeSnapshot.total_files}</p>
            </div>
            <div className="p-4 rounded-lg border border-slate-800 bg-[#111827]">
              <p className="text-xs text-slate-400">TypeScript Files</p>
              <p className="text-xl font-bold text-white tabular-nums mt-1">{activeSnapshot.ts_file_count}</p>
            </div>
            <div className="p-4 rounded-lg border border-slate-800 bg-[#111827]">
              <p className="text-xs text-slate-400">Exported Symbols</p>
              <p className="text-xl font-bold text-white tabular-nums mt-1">{activeSnapshot.symbol_count}</p>
            </div>
            <div className="p-4 rounded-lg border border-slate-800 bg-[#111827]">
              <p className="text-xs text-slate-400">Existing Test Files</p>
              <p className="text-xl font-bold text-white tabular-nums mt-1">{activeSnapshot.test_file_count}</p>
            </div>
          </div>

          <div className="p-5 rounded-lg border border-slate-800 bg-[#111827] space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <h4 className="text-sm font-semibold text-white">
                Extracted Exported Symbols ({filteredSymbols.length})
              </h4>
              <div className="relative">
                <Search className="w-3.5 h-3.5 text-slate-500 absolute left-3 top-2.5" />
                <input
                  type="text"
                  value={symbolFilter}
                  onChange={(e) => setSymbolFilter(e.target.value)}
                  placeholder="Filter by symbol or file path..."
                  className="pl-8 pr-3 py-1.5 rounded-md border border-slate-700 bg-[#0A0E17] text-xs text-slate-100 w-72"
                />
              </div>
            </div>

            <div className="overflow-x-auto max-h-96 overflow-y-auto">
              <table className="w-full text-left text-xs">
                <thead className="sticky top-0 bg-[#111827] border-b border-slate-800 text-slate-400">
                  <tr>
                    <th className="py-2 pr-3 font-medium">Symbol</th>
                    <th className="py-2 pr-3 font-medium">Kind</th>
                    <th className="py-2 pr-3 font-medium">File</th>
                    <th className="py-2 pr-3 font-medium text-right">Line</th>
                    <th className="py-2 font-medium">Signature</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {filteredSymbols.slice(0, 150).map((sym, idx) => (
                    <tr key={`${sym.file}-${sym.name}-${idx}`} className="hover:bg-slate-800/30">
                      <td className="py-2 pr-3 font-mono text-slate-100 font-medium">{sym.name}</td>
                      <td className="py-2 pr-3 text-slate-400">{sym.kind}</td>
                      <td className="py-2 pr-3 font-mono text-slate-400">{sym.file}</td>
                      <td className="py-2 pr-3 font-mono tabular-nums text-right text-slate-400">
                        {sym.line}
                      </td>
                      <td className="py-2 font-mono text-slate-500 truncate max-w-md">{sym.signature}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
