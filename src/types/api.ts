export type PageId =
  | "overview"
  | "analyzer"
  | "generator"
  | "tasks"
  | "solutions"
  | "tests"
  | "harbor"
  | "history"
  | "quality"
  | "settings";

export interface EnvironmentCapabilities {
  git_available: boolean;
  node_available: boolean;
  bun_available: boolean;
  npm_available: boolean;
  docker_available: boolean;
  harbor_cli_available: boolean;
  harbor_version: string | null;
  gemini_configured: boolean;
  gemini_model: string;
  timestamp: string;
}

export interface DashboardOverview {
  capabilities: EnvironmentCapabilities;
  counts: {
    repositories: number;
    snapshots: number;
    tasks: number;
    reference_solutions: number;
    test_runs: number;
    tests_passed: number;
    harbor_packages: number;
    harbor_lint_passed: number;
    validation_passed: number;
    validation_failed: number;
    validation_needs_review: number;
    average_quality_score: number | null;
  };
  active_repository: {
    id: number;
    name: string;
    repo_url: string;
    baseline_commit_sha: string | null;
    baseline_verified: boolean;
  } | null;
  latest_snapshot: {
    id: number;
    commit_sha: string;
    ts_file_count: number;
    test_file_count: number;
    symbol_count: number;
    ts_compiler_available: boolean;
  } | null;
  category_breakdown: Array<{ category: string; count: number }>;
  difficulty_breakdown: Array<{ difficulty: string; count: number }>;
  recent_runs: Array<{
    id: number;
    task_id: string | null;
    stage: string;
    status: string;
    exit_code: number | null;
    duration_ms: number;
    created_at: string | null;
  }>;
}

export interface RepositoryRecord {
  id: number;
  name: string;
  repo_url: string;
  local_path: string;
  default_branch: string;
  baseline_commit_sha: string | null;
  baseline_verified: boolean;
  last_cloned_at: string | null;
  snapshot_count: number;
}

export interface ExportSymbol {
  name: string;
  kind: string;
  file: string;
  line: number;
  signature: string;
}

export interface SourceFileSummary {
  path: string;
  lines: number;
  bytes: number;
  parser: string;
  export_count: number;
  exports: Array<{ name: string; kind: string; line: number; signature: string }>;
  imports: string[];
}

export interface RepositorySnapshot {
  id: number;
  repository_id: number;
  commit_sha: string;
  commit_message: string;
  commit_author: string;
  commit_date: string;
  total_files: number;
  ts_file_count: number;
  test_file_count: number;
  symbol_count: number;
  ts_compiler_available: boolean;
  package_info: {
    root?: Record<string, unknown>;
    workspaces?: Array<{
      dir: string;
      name: string;
      version: string;
      description?: string;
    }>;
  };
  directory_tree: string[];
  source_files: SourceFileSummary[];
  test_files: string[];
  exported_symbols: ExportSymbol[];
  created_at: string | null;
}

export interface TaskCore {
  task_id: string;
  title: string;
  repository_name: string;
  baseline_commit_sha: string;
  category: string;
  difficulty: string;
  problem_description: string;
  relevant_files: string[];
  target_symbols: string[];
  implementation_requirements: string[];
  acceptance_criteria: string[];
  expected_behavior: string;
  test_requirements: string[];
  grounding_verified: boolean;
  status: string;
  created_at: string | null;
}

export interface ReferenceSolutionRecord {
  id?: number;
  task_id?: string | null;
  task_title?: string | null;
  worktree_path?: string;
  branch_name: string;
  baseline_commit_sha?: string;
  solution_commit_sha: string | null;
  patch_sha256: string;
  patch_diff: string;
  modified_files: string[];
  summary: string;
  applies_cleanly: boolean;
  tests_passed: boolean;
  test_summary?: Record<string, unknown>;
  created_at?: string | null;
}

export interface TestResultRecord {
  id?: number;
  task_id?: string | null;
  task_title?: string | null;
  test_file_path: string;
  test_code?: string;
  existing_test_files: string[];
  baseline_exit_code: number | null;
  baseline_output?: string;
  baseline_passed: boolean;
  reference_exit_code: number | null;
  reference_output?: string;
  reference_passed: boolean;
  regression_exit_code: number | null;
  regression_output?: string;
  regression_passed: boolean;
  baseline_failed_as_expected: boolean;
  duration_ms: number;
  created_at?: string | null;
}

export interface HarborPackageRecord {
  id?: number;
  task_id?: string | null;
  task_title?: string | null;
  package_name: string;
  package_dir?: string;
  harbor_version: string;
  schema_version: string;
  task_toml?: string;
  lint_passed: boolean;
  lint_findings: Array<{ rule?: string; path?: string; line?: number; message?: string }>;
  docker_available: boolean;
  execution_status: string;
  execution_output?: string;
  reward_value?: number | null;
  files_manifest: string[];
  created_at?: string | null;
}

export interface ValidationCheck {
  name: string;
  passed: boolean;
  detail: string;
}

export interface ValidationReportRecord {
  id?: number;
  task_id?: string | null;
  task_title?: string | null;
  status: "PASSED" | "FAILED" | "NEEDS_REVIEW";
  checks: ValidationCheck[];
  passed_checks: number;
  total_checks: number;
  overall_quality_score: number;
  quality_dimensions: Record<string, number>;
  scoring_methodology?: {
    description: string;
    weights: Record<string, number>;
    rules: Record<string, string>;
  };
  summary: string;
  created_at?: string | null;
}

export interface TaskBundle {
  task: TaskCore;
  reference_solution: ReferenceSolutionRecord | null;
  test_result: TestResultRecord | null;
  harbor_package: HarborPackageRecord | null;
  validation_report: ValidationReportRecord | null;
}

export interface ExecutionRunRecord {
  id: number;
  task_id: string | null;
  stage: string;
  command: string;
  status: string;
  exit_code: number | null;
  duration_ms: number;
  output_log: string;
  details: Record<string, unknown>;
  created_at: string | null;
}

export interface SettingsPayload {
  default_repo_url: string;
  default_branch: string;
  pinned_commit_sha: string;
  gemini_model: string;
  harbor_version: string;
  harbor_verifier_mode: "separate" | "shared";
  test_timeout_sec: number;
  capabilities: EnvironmentCapabilities;
}
