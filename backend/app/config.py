from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"

load_dotenv(PROJECT_ROOT / ".env")

DATA_DIR = PROJECT_ROOT / "data"
WORKSPACES_DIR = PROJECT_ROOT / "workspaces"
REPOS_DIR = WORKSPACES_DIR / "repos"
WORKTREES_DIR = WORKSPACES_DIR / "worktrees"
GENERATED_TASKS_DIR = PROJECT_ROOT / "generated_tasks"
HARBOR_TASKS_DIR = PROJECT_ROOT / "harbor_tasks"
EXPORTS_DIR = PROJECT_ROOT / "exports"
SCRIPTS_DIR = PROJECT_ROOT / "scripts"

for _d in (
    DATA_DIR,
    WORKSPACES_DIR,
    REPOS_DIR,
    WORKTREES_DIR,
    GENERATED_TASKS_DIR,
    HARBOR_TASKS_DIR,
    EXPORTS_DIR,
):
    _d.mkdir(parents=True, exist_ok=True)


def get_db_path() -> Path:
    raw = os.getenv("TASKFORGE_DB_PATH", str(DATA_DIR / "taskforge.db"))
    p = Path(raw)
    if not p.is_absolute():
        p = PROJECT_ROOT / p
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


DEFAULT_REPO_URL = os.getenv(
    "TASKFORGE_DEFAULT_REPO_URL", "https://github.com/colinhacks/zod"
)
DEFAULT_GEMINI_MODEL = os.getenv("TASKFORGE_GEMINI_MODEL", "gemini-4-hydrogen")
HARBOR_PINNED_VERSION = "0.25.0"

TASK_CATEGORIES = [
    "Bug Fixing",
    "Feature Implementation",
    "TypeScript Type Improvements",
    "Validation Logic",
    "API Behavior Changes",
    "Error Handling",
    "Refactoring",
    "Test Coverage Improvements",
]

DIFFICULTY_LEVELS = ["easy", "medium", "hard"]


def resolve_harbor_bin() -> str | None:
    venv_bin = BACKEND_DIR / ".venv" / "bin" / "harbor"
    if venv_bin.exists():
        return str(venv_bin)
    import shutil

    return shutil.which("harbor")
