# ZOD TASKFORGE AI

Automated Repository-Aware Coding Task Generation & Validation Platform for [`colinhacks/zod`](https://github.com/colinhacks/zod) and **Harbor v0.25.0**.

Built for the **Innodata Hackathon 2026 – Coding Task Factory** track.

## 1. Project Overview

ZOD TASKFORGE AI is a repository-aware engineering task factory that transforms an actual open-source TypeScript codebase (`colinhacks/zod`) at a verified Git commit SHA into Harbor v0.25.0–compatible coding benchmark packages, complete with isolated Git worktree reference solutions, baseline-vs-reference Vitest execution verification, 12-point automated validation, and transparent rule-based quality scoring.

## 2. Hackathon Challenge Alignment

- **Repository Grounding**: Clones `https://github.com/colinhacks/zod`, verifies exact baseline commit SHAs, and extracts real exported functions, classes, types, schemas, and test files via `scripts/ts_ast_extractor.mjs`.
- **Anti-Hallucination Guardrails**: Every generated task is checked against the cloned file tree and AST symbol table before persistence.
- **Isolated Reference Solutions**: Solutions are implemented in dedicated Git worktrees (`workspaces/worktrees/<task_id>-sol`) so the baseline clone stays untouched.
- **Dual-Run Test Discrimination**: Generated Vitest tests run against both the baseline commit (verifying failure before fix) and the reference worktree (verifying pass + regression safety).
- **Harbor v0.25.0 Native**: Packages tasks using `harbor==0.25.0` (`TaskConfig` `schema_version = "1.4"`) and validates them with `harbor lint --json`.
- **Zero Fake Data**: Starts with an empty SQLite database; every metric, commit SHA, diff, exit code, and score comes strictly from real operations.

## 3. Problem Statement

Creating high-signal coding agent benchmarks manually is slow, error-prone, and often suffers from unverified prompts, leaked solutions, missing regression tests, or invalid container definitions. Automated synthesis without repository grounding hallucinates nonexistent symbols and fails reproducibility checks.

## 4. Proposed Solution

A 10-stage deterministic + AI-assisted pipeline:

```text
SOURCE REPOSITORY (colinhacks/zod)
  ↓  git clone + checkout + commit SHA verification
REPOSITORY ANALYSIS
  ↓  scripts/ts_ast_extractor.mjs (TypeScript AST & exports)
CODE STRUCTURE EXTRACTION
  ↓  Gemini structured generation + AST/file grounding check
TASK GENERATION
  ↓  git worktree add + reference edits + git apply --check
REFERENCE SOLUTION CREATION
  ↓  Vitest suite generation + dual baseline/reference runs
TEST GENERATION & EXECUTION
  ↓  harbor.models.task.config.TaskConfig (schema_version="1.4")
HARBOR TASK PACKAGING & LINT (harbor==0.25.0)
  ↓  docker / harbor run -a oracle (when Docker is available)
DOCKER EXECUTION
  ↓  12-point evidence check (PASSED / FAILED / NEEDS_REVIEW)
AUTOMATED VALIDATION
  ↓  7-dimension weighted rubric
TASK QUALITY REPORT & EXPORT
```

## 5. System Architecture & Technology Stack

- **Frontend**: React 19, TypeScript, Vite, Tailwind CSS v4, Lucide React, Recharts (`src/`)
- **Server Bridge**: Express + `tsx` on port `3000` proxying `/api/*` to FastAPI (`server.ts`)
- **Backend**: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.x (`backend/app/`)
- **Database**: SQLite (`data/taskforge.db`) with 8 core persistent models + `AppSettings`
- **AST Tooling**: `scripts/ts_ast_extractor.mjs` (TypeScript Compiler API when installed in target repo, structural TypeScript scanner fallback)
- **LLM Engine**: Server-side `google-genai` SDK (`gemini-4-hydrogen` default)
- **Benchmark Harness**: `harbor==0.25.0` (`harbor lint`, `TaskConfig` schema `1.4`, `harbor run`)

## 6. Installation Instructions

### Prerequisites

- Node.js 22+ and `npm` / `bun`
- Python 3.12+ (managed via `uv` or standard venv)
- `git`
- Optional for container execution: Docker Engine / Docker Desktop

### Setup

```bash
# 1. Install Node.js frontend and bridge dependencies
npm install

# 2. Install Python 3.12 backend dependencies (including harbor==0.25.0)
uv venv backend/.venv --python 3.12
uv pip install --python backend/.venv/bin/python -r backend/requirements.txt

# 3. Configure environment variables
cp .env.example .env
# Set GEMINI_API_KEY in .env (or AI Studio Secrets)

# 4. Start full-stack dev server (Express + Vite on :3000, FastAPI on :8000)
npm run dev
```

Or run via Docker Compose on a Docker host:

```bash
docker compose up --build
```

## 7. Repository Cloning & Baseline Commit Verification

1. Open **Repository Analyzer** (`POST /api/repositories/clone`).
2. Default repository URL is `https://github.com/colinhacks/zod` on `main`.
3. Optionally supply a specific commit SHA, or verify/switch commits later via **Verify & Pin Commit** (`POST /api/repositories/verify-commit`).
4. Run **Run AST Analysis** (`POST /api/repositories/analyze`) to persist a `RepositorySnapshot` containing tracked files, `package.json` workspace metadata, test files, and exported symbols.

## 8. Task Generation Workflow

Open **Task Generator** (`POST /api/tasks/generate`), select an AST snapshot, choose one of the 8 supported categories (`Bug Fixing`, `Feature Implementation`, `TypeScript Type Improvements`, `Validation Logic`, `API Behavior Changes`, `Error Handling`, `Refactoring`, `Test Coverage Improvements`), choose difficulty (`easy`, `medium`, `hard`), and optionally pin a specific Zod source file.

## 9. Reference Solution Workflow

In **Generated Tasks** or **Reference Solutions** (`POST /api/tasks/{task_id}/reference-solution`), TaskForge creates an isolated Git worktree (`workspaces/worktrees/<task_id>-sol`), implements changes strictly inside the worktree, generates a `git diff` patch + SHA-256 digest, commits on `taskforge/<task_id>`, and verifies clean application with `git apply --check`.

## 10. Automated Testing

In **Test Validation** (`POST /api/tasks/{task_id}/tests/run`), TaskForge generates a Vitest file (`*.test.ts`) and runs it twice:
1. Against an isolated baseline worktree at `baseline_commit_sha` (expected to fail before the fix).
2. Against the reference solution worktree alongside matching existing Zod regression tests (expected to exit `0`).

## 11. Harbor v0.25.0 Integration & Docker Execution

Harbor packages are generated under `harbor_tasks/<task_slug>/` using `harbor.models.task.config.TaskConfig` (`schema_version = "1.4"`):

```text
harbor_tasks/<task_slug>/
├── task.toml               # schema_version = "1.4", [task], [metadata], [verifier], [agent], [environment]
├── instruction.md          # Task prompt without solution leaks
├── README.md               # Verification commands
├── environment/
│   └── Dockerfile          # Pinned node:22.14.0-bookworm + git checkout at baseline SHA
├── solution/
│   ├── solve.sh            # Applies solution.patch inside /workspace
│   └── solution.patch      # Verified git diff
└── tests/
    ├── Dockerfile          # Separate verifier image (when verifier_mode = "separate")
    ├── test.sh             # Runs Vitest & writes 1 or 0 to /logs/verifier/reward.txt
    └── generated.test.ts   # Generated Vitest verification suite
```

Every package is statically checked with the installed `harbor==0.25.0` CLI:

```bash
backend/.venv/bin/harbor lint harbor_tasks/<task_slug> --json
```

When Docker is available, execute live oracle verification:

```bash
backend/.venv/bin/harbor run -p harbor_tasks/<task_slug> -a oracle
```

## 12. Validation & Evaluation Methodology

`backend/app/services/validation_engine.py` evaluates 12 concrete checks (`source_repository_exists`, `baseline_commit_valid`, `referenced_files_exist`, `referenced_symbols_exist`, `instructions_clear_no_leak`, `acceptance_criteria_testable`, `dependencies_available`, `reference_solution_applies_cleanly`, `tests_execute_and_discriminate`, `regression_checks_pass`, `harbor_package_valid`, `reproducibility_verified`) and assigns `PASSED`, `FAILED`, or `NEEDS_REVIEW`.

`backend/app/services/quality_scorer.py` computes a weighted 0–100 score from:
- `task_clarity` (15%)
- `repository_relevance` (15%)
- `implementation_feasibility` (15%)
- `test_coverage` (20%)
- `regression_safety` (15%)
- `reproducibility` (10%)
- `technical_complexity` (10%)

## 13. API Documentation

Interactive OpenAPI/Swagger documentation is served by FastAPI at `/docs` (port 8000 directly or proxied). Key endpoints:

- `GET /api/health` — DB & runtime capability checks
- `GET /api/dashboard/overview` — Real persisted counts and breakdowns
- `POST /api/repositories/clone` — Clone/fetch GitHub repository
- `POST /api/repositories/verify-commit` — Verify & pin commit SHA
- `POST /api/repositories/analyze` — Run TypeScript AST extraction
- `POST /api/tasks/generate` — Generate AST-grounded tasks
- `GET /api/tasks` / `GET /api/tasks/{task_id}` — Retrieve tasks & artifacts
- `POST /api/tasks/{task_id}/reference-solution` — Create isolated worktree solution
- `POST /api/tasks/{task_id}/tests/run` — Run baseline vs reference + regression Vitest
- `POST /api/harbor/package` — Generate Harbor v0.25.0 package & run `harbor lint`
- `POST /api/harbor/execute` — Run `harbor run` when Docker daemon is present
- `POST /api/tasks/{task_id}/validate` — Run 12-point validation & quality scorer
- `GET /api/exports/task/{task_id}`, `POST /api/exports/collection`, `GET /api/exports/validation/{task_id}`, `GET /api/exports/tests/{task_id}`, `GET /api/exports/harbor/{task_id}` — Export JSON and `.tar.gz` bundles

## 14. Running Tests

```bash
# Backend automated test suite
backend/.venv/bin/pytest backend/tests -v

# Frontend TypeScript check & production Vite build
npm run lint
npm run build
```

## 15. Known Limitations & Future Improvements

- **Docker-in-Sandbox**: Environments without a Docker daemon (such as restricted cloud sandboxes) validate Harbor v0.25.0 packages via `harbor lint --json` and local Vitest worktrees while marking live container execution as `UNVERIFIED_NO_DOCKER`.
- **Future Improvements**: Add multi-agent comparison runs (`harbor run -a ...`) and TypeScript compiler (`tsc --noEmit`) type-level test assertions (`vitest.compile.config.ts`) inside Harbor verifiers.
