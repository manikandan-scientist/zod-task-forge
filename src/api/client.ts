import type {
  DashboardOverview,
  ExecutionRunRecord,
  HarborPackageRecord,
  ReferenceSolutionRecord,
  RepositoryRecord,
  RepositorySnapshot,
  SettingsPayload,
  TaskBundle,
  TestResultRecord,
  ValidationReportRecord,
} from "../types/api";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const isGet = !init?.method || init.method.toUpperCase() === "GET";
  const maxAttempts = isGet ? 5 : 1;

  for (let attempt = 1; attempt <= maxAttempts; attempt++) {
    const res = await fetch(path, {
      headers: {
        "Content-Type": "application/json",
        ...(init?.headers || {}),
      },
      ...init,
    });

    if (res.status === 503 && attempt < maxAttempts) {
      await new Promise((r) => setTimeout(r, 1500));
      continue;
    }

    if (!res.ok) {
      let message = `HTTP ${res.status}`;
      try {
        const body = await res.json();
        if (body?.detail) {
          message = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
        }
      } catch {
        const text = await res.text();
        if (text) message = text;
      }
      throw new Error(message);
    }

    return (await res.json()) as T;
  }

  throw new Error("Backend request failed after retries");
}

export const api = {
  getOverview: () => request<DashboardOverview>("/api/dashboard/overview"),
  getRepositories: () => request<RepositoryRecord[]>("/api/repositories"),
  cloneRepository: (payload: {
    repo_url: string;
    branch: string;
    baseline_commit_sha?: string | null;
    install_dependencies: boolean;
  }) =>
    request<RepositoryRecord>("/api/repositories/clone", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  verifyCommit: (payload: { repository_id: number; commit_sha: string }) =>
    request<{
      valid: boolean;
      commit_sha: string;
      author?: string;
      date?: string;
      message?: string;
      error?: string;
    }>("/api/repositories/verify-commit", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  analyzeRepository: (payload: { repository_id: number; commit_sha?: string | null }) =>
    request<RepositorySnapshot>("/api/repositories/analyze", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getSnapshots: () => request<RepositorySnapshot[]>("/api/repositories/snapshots"),
  generateTasks: (payload: {
    snapshot_id: number;
    category: string;
    difficulty: "easy" | "medium" | "hard";
    count: number;
    focus_file?: string | null;
    custom_guidance?: string | null;
  }) =>
    request<{ generated_count: number; tasks: TaskBundle["task"][] }>("/api/tasks/generate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getTasks: () => request<TaskBundle[]>("/api/tasks"),
  getTask: (taskId: string) => request<TaskBundle>(`/api/tasks/${encodeURIComponent(taskId)}`),
  createReferenceSolution: (taskId: string) =>
    request<ReferenceSolutionRecord>(
      `/api/tasks/${encodeURIComponent(taskId)}/reference-solution`,
      { method: "POST" },
    ),
  getSolutions: () => request<ReferenceSolutionRecord[]>("/api/solutions"),
  runTaskTests: (taskId: string) =>
    request<TestResultRecord>(`/api/tasks/${encodeURIComponent(taskId)}/tests/run`, {
      method: "POST",
    }),
  getTestResults: () => request<TestResultRecord[]>("/api/tests"),
  createHarborPackage: (payload: {
    task_id: string;
    verifier_mode: "separate" | "shared";
    author_name: string;
    author_email: string;
  }) =>
    request<HarborPackageRecord>("/api/harbor/package", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  executeHarborPackage: (payload: { task_id: string; agent: string }) =>
    request<HarborPackageRecord>("/api/harbor/execute", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getHarborPackages: () => request<HarborPackageRecord[]>("/api/harbor/packages"),
  validateTask: (taskId: string) =>
    request<ValidationReportRecord>(`/api/tasks/${encodeURIComponent(taskId)}/validate`, {
      method: "POST",
    }),
  getQualityReports: () =>
    request<{
      methodology: ValidationReportRecord["scoring_methodology"];
      reports: ValidationReportRecord[];
    }>("/api/quality/reports"),
  getExecutions: () => request<ExecutionRunRecord[]>("/api/executions"),
  getSettings: () => request<SettingsPayload>("/api/settings"),
  updateSettings: (payload: Partial<SettingsPayload>) =>
    request<SettingsPayload>("/api/settings", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  exportCollection: async () => {
    const res = await fetch("/api/exports/collection", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ include_solutions: true, include_validation: true }),
    });
    if (!res.ok) throw new Error(`Export failed (${res.status})`);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "zod-taskforge-collection.json";
    a.click();
    URL.revokeObjectURL(url);
  },
};
