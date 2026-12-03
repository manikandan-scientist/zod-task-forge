# ZOD TASKFORGE AI

**Repository-Aware Coding Task Generation and Validation Platform**

Built around the [Zod](https://github.com/colinhacks/zod) TypeScript repository and Harbor v0.25.0.

**Innodata Hackathon 2026 – Coding Task Factory**

---

## 1. Project Overview

ZOD TASKFORGE AI is a repository-aware engineering task generation platform designed to create, test, validate, and package software engineering tasks from real-world open-source codebases.

The system uses the Zod TypeScript repository as its primary source. It analyzes repository structure, identifies existing files and exported symbols, generates coding tasks, prepares independent reference solutions, and validates task correctness through automated testing.

The platform also supports Harbor v0.25.0-compatible task packaging to enable standardized coding-agent evaluation.

## 2. Problem Statement

Creating reliable coding tasks for AI coding agents requires significant manual effort.

Common challenges include:

- Tasks referencing files or functions that do not exist.
- Unclear requirements and acceptance criteria.
- Missing or ineffective test cases.
- Reference solutions modifying the original repository.
- Lack of reproducible testing environments.
- Inconsistent task packaging and validation.

These issues reduce the reliability of coding benchmarks and make it difficult to evaluate coding agents consistently.

## 3. Proposed Solution

ZOD TASKFORGE AI provides an integrated workflow for repository analysis, task generation, reference implementation, automated testing, and validation.

### Key Features

- **Repository Analysis:** Clones and analyzes the selected Git repository.
- **Commit Verification:** Records and verifies the baseline commit SHA.
- **Automated Task Generation:** Creates coding tasks based on actual repository files and symbols.
- **Reference Solutions:** Creates isolated reference implementations using Git worktrees.
- **Automated Testing:** Runs generated Vitest tests against baseline and reference implementations.
- **Harbor Integration:** Generates Harbor-compatible task packages.
- **Task Validation:** Evaluates task quality, correctness, and reproducibility.
- **Quality Scoring:** Produces a weighted quality score based on validation criteria.

## 4. System Workflow

```text
        SOURCE REPOSITORY
          (Zod / GitHub)
                |
                v
       REPOSITORY ANALYSIS
                |
                v
        CODE STRUCTURE
          EXTRACTION
                |
                v
        TASK GENERATION
                |
                v
     REFERENCE SOLUTION
          CREATION
                |
                v
       AUTOMATED TESTING
                |
                v
       HARBOR PACKAGING
                |
                v
      TASK VALIDATION
                |
                v
       QUALITY REPORT
          & EXPORT
```

## 5. Technology Stack

| Component | Technologies |
|---|---|
| Frontend | React 19, TypeScript, Vite |
| UI Framework | Tailwind CSS v4 |
| Server Bridge | Express, tsx |
| Backend | Python 3.12, FastAPI |
| Data Validation | Pydantic |
| Database | SQLite, SQLAlchemy |
| Repository Management | Git |
| Code Analysis | TypeScript AST |
| Testing | Vitest, Pytest |
| Task Execution | Harbor v0.25.0 |
| Containerization | Docker |
| AI Integration | Google GenAI SDK |

## 6. Installation

### Prerequisites

Make sure the following tools are installed:

- Node.js 22+
- npm or bun
- Python 3.12+
- Git
- Docker (required for container-based execution)

### Step 1: Clone the Project

```bash
git clone https://github.com/manikandan-scientist/zod-taskforge.git

cd zod-taskforge
```

### Step 2: Install Frontend Dependencies

```bash
npm install
```

### Step 3: Configure Python Environment

```bash
uv venv backend/.venv --python 3.12

uv pip install --python backend/.venv/bin/python -r backend/requirements.txt
```

### Step 4: Configure Environment Variables

Create a local environment file:

```bash
cp .env.example .env
```

Configure the required environment variables, including the model API key.

Keep API keys and other credentials private. Do not commit `.env` to GitHub.

### Step 5: Start the Application

```bash
npm run dev
```

The development environment uses:

- Frontend and Express server: `http://localhost:3000`
- FastAPI backend: `http://localhost:8000`

### Docker Deployment

To start using Docker Compose:

```bash
docker compose up --build
```

## 7. Repository Analysis

The platform uses the Zod repository as its default source:

```text
https://github.com/colinhacks/zod
```

The repository analysis workflow:

1. Clones the selected repository.
2. Checks out the requested branch or commit.
3. Records the baseline commit SHA.
4. Extracts TypeScript source files.
5. Identifies exported functions, classes, types, and schemas.
6. Collects existing test files and repository metadata.
7. Stores the analysis results for task generation.

## 8. Task Generation

The Task Generator creates coding tasks using repository analysis results.

### Supported Task Categories

1. Bug Fixing
2. Feature Implementation
3. TypeScript Type Improvements
4. Validation Logic
5. API Behavior Changes
6. Error Handling
7. Refactoring
8. Test Coverage Improvements

### Difficulty Levels

- Easy
- Medium
- Hard

Generated tasks include requirements, expected behavior, acceptance criteria, and relevant repository references.

## 9. Reference Solution Generation

Reference implementations are created separately from the original repository checkout.

The workflow:

1. Creates an isolated Git worktree.
2. Implements the required changes.
3. Generates a Git patch.
4. Calculates a SHA-256 digest.
5. Checks patch applicability.
6. Preserves the baseline repository state.

This approach helps prevent reference changes from affecting the original source checkout.

## 10. Automated Testing

The platform uses Vitest for generated TypeScript test suites.

Testing is performed in two stages:

**Baseline Testing**

The generated tests are executed against the original baseline commit to check whether the requested behavior is missing.

**Reference Solution Testing**

The same tests are executed against the reference implementation to verify the expected behavior.

Existing regression tests are also considered to identify unintended changes.

## 11. Harbor Integration

The project targets Harbor v0.25.0 for standardized task packaging and execution.

Generated task packages are organized under:

```text
harbor_tasks/<task_slug>/
│
├── task.toml
├── instruction.md
├── README.md
│
├── environment/
│   └── Dockerfile
│
├── solution/
│   ├── solve.sh
│   └── solution.patch
│
└── tests/
    ├── Dockerfile
    ├── test.sh
    └── generated.test.ts
```

### Validate a Harbor Package

```bash
backend/.venv/bin/harbor lint harbor_tasks/<task_slug> --json
```

### Execute a Harbor Task

When Docker is available:

```bash
backend/.venv/bin/harbor run -p harbor_tasks/<task_slug> -a oracle
```

Live execution requires a working Docker environment.

## 12. Validation and Quality Assessment

The validation engine checks task quality across multiple dimensions.

### Validation Criteria

- Source repository availability
- Baseline commit verification
- Referenced file existence
- Referenced symbol existence
- Instruction clarity
- Acceptance criteria
- Dependency availability
- Reference patch applicability
- Automated test execution
- Regression test results
- Harbor package validation
- Reproducibility

Each validation check is assigned one of the following statuses:

- `PASSED`
- `FAILED`
- `NEEDS_REVIEW`

### Quality Scoring

The quality scorer uses the following weighted criteria:

| Evaluation Criteria | Weight |
|---|---:|
| Task Clarity | 15% |
| Repository Relevance | 15% |
| Implementation Feasibility | 15% |
| Test Coverage | 20% |
| Regression Safety | 15% |
| Reproducibility | 10% |
| Technical Complexity | 10% |
| **Total** | **100%** |

Scores are intended to reflect actual validation evidence.

## 13. API Documentation

FastAPI provides interactive API documentation at:

```text
http://localhost:8000/docs
```

### Main API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/health` | Application health check |
| GET | `/api/dashboard/overview` | Dashboard statistics |
| POST | `/api/repositories/clone` | Clone repository |
| POST | `/api/repositories/verify-commit` | Verify baseline commit |
| POST | `/api/repositories/analyze` | Analyze repository |
| POST | `/api/tasks/generate` | Generate coding tasks |
| GET | `/api/tasks` | List generated tasks |
| GET | `/api/tasks/{task_id}` | Retrieve task details |
| POST | `/api/tasks/{task_id}/reference-solution` | Generate reference solution |
| POST | `/api/tasks/{task_id}/tests/run` | Execute automated tests |
| POST | `/api/harbor/package` | Generate Harbor package |
| POST | `/api/harbor/execute` | Execute Harbor task |
| POST | `/api/tasks/{task_id}/validate` | Validate generated task |

## 14. Running Tests

### Backend Tests

```bash
backend/.venv/bin/pytest backend/tests -v
```

### Frontend Checks

```bash
npm run lint
```

### Production Build

```bash
npm run build
```

## 15. Future Improvements

Potential improvements include:

- Multi-agent coding evaluation.
- Advanced TypeScript compiler-based validation.
- Expanded repository support.
- Improved task difficulty classification.
- Additional benchmark evaluation metrics.
- Enhanced task reproducibility and execution reporting.

## 16. Project Information

**Project Name:** ZOD TASKFORGE AI

**Hackathon:** Innodata Hackathon 2026

**Track:** Coding Task Factory

**Primary Repository:** [colinhacks/zod](https://github.com/colinhacks/zod)

**Project Repository:** [manikandan-scientist/zod-taskforge](https://github.com/manikandan-scientist/zod-taskforge)

---

*ZOD TASKFORGE AI — Building reproducible, repository-grounded coding tasks for reliable software engineering evaluation.*
