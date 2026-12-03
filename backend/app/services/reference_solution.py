from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.config import WORKTREES_DIR
from app.models.db_models import ExecutionRun, GeneratedTask, ReferenceSolution, Repository
from app.services.gemini_client import generate_structured_json


def _run_git(cmd: list[str], cwd: Path, timeout: int = 120) -> tuple[int, str, str]:
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        timeout=timeout,
        shell=False,
    )
    return proc.returncode, proc.stdout, proc.stderr


def ensure_worktree(
    *,
    repo_dir: Path,
    worktree_dir: Path,
    commit_sha: str,
    branch_name: str | None = None,
) -> None:
    if worktree_dir.exists():
        _run_git(["git", "worktree", "remove", "--force", str(worktree_dir)], cwd=repo_dir)
        if worktree_dir.exists():
            shutil.rmtree(worktree_dir, ignore_errors=True)
    _run_git(["git", "worktree", "prune"], cwd=repo_dir)

    if branch_name:
        _run_git(["git", "branch", "-D", branch_name], cwd=repo_dir)
        rc, out, err = _run_git(
            ["git", "worktree", "add", "-b", branch_name, str(worktree_dir), commit_sha],
            cwd=repo_dir,
        )
    else:
        rc, out, err = _run_git(
            ["git", "worktree", "add", "--detach", str(worktree_dir), commit_sha],
            cwd=repo_dir,
        )
    if rc != 0:
        raise RuntimeError(f"Failed to create git worktree: {err or out}")

    # Link root and package node_modules from base clone so Vitest runs fast without mutating base repo
    base_nm = repo_dir / "node_modules"
    wt_nm = worktree_dir / "node_modules"
    if base_nm.exists() and not wt_nm.exists():
        wt_nm.symlink_to(base_nm, target_is_directory=True)

    base_packages = repo_dir / "packages"
    wt_packages = worktree_dir / "packages"
    if base_packages.is_dir() and wt_packages.is_dir():
        for pkg in base_packages.iterdir():
            pkg_nm = pkg / "node_modules"
            target_nm = wt_packages / pkg.name / "node_modules"
            if pkg_nm.exists() and (wt_packages / pkg.name).is_dir() and not target_nm.exists():
                target_nm.symlink_to(pkg_nm, target_is_directory=True)


def create_reference_solution(db: Session, *, task_id: str) -> ReferenceSolution:
    task = db.query(GeneratedTask).filter(GeneratedTask.task_id == task_id).first()
    if not task:
        raise ValueError(f"Task '{task_id}' not found.")
    repo = db.query(Repository).filter(Repository.id == task.repository_id).first()
    if not repo:
        raise ValueError("Parent repository not found.")

    repo_dir = Path(repo.local_path)
    if not (repo_dir / ".git").exists():
        raise ValueError("Cloned repository does not exist on disk.")

    started = time.monotonic()
    worktree_dir = (WORKTREES_DIR / f"{task.task_id}-sol").resolve()
    branch_name = f"taskforge/{task.task_id}"

    ensure_worktree(
        repo_dir=repo_dir,
        worktree_dir=worktree_dir,
        commit_sha=task.baseline_commit_sha,
        branch_name=branch_name,
    )

    file_contents: list[str] = []
    for rel in task.relevant_files:
        p = (worktree_dir / rel).resolve()
        if not str(p).startswith(str(worktree_dir) + os.sep) or not p.is_file():
            raise ValueError(f"Referenced file '{rel}' does not exist at baseline commit.")
        text = p.read_text(encoding="utf-8", errors="replace")
        file_contents.append(f"### FILE: {rel}\n```ts\n{text}\n```")

    prompt = (
        f"Implement the independent reference solution for the following coding task in '{repo.name}' "
        f"(baseline commit {task.baseline_commit_sha}).\n\n"
        f"Title: {task.title}\n"
        f"Category: {task.category}\n"
        f"Problem Description:\n{task.problem_description}\n\n"
        f"Implementation Requirements:\n"
        + "\n".join(f"- {r}" for r in task.implementation_requirements)
        + "\n\nAcceptance Criteria:\n"
        + "\n".join(f"- {c}" for c in task.acceptance_criteria)
        + f"\n\nExpected Behavior:\n{task.expected_behavior}\n\n"
        + "Modify ONLY the necessary TypeScript source file(s) from the files provided below. "
        + "Return the complete updated file contents for every modified file so TypeScript compiles cleanly.\n\n"
        + "\n\n".join(file_contents)
    )

    schema = {
        "type": "OBJECT",
        "properties": {
            "summary": {"type": "STRING"},
            "edits": {
                "type": "ARRAY",
                "items": {
                    "type": "OBJECT",
                    "properties": {
                        "file_path": {"type": "STRING"},
                        "updated_content": {"type": "STRING"},
                    },
                    "required": ["file_path", "updated_content"],
                },
            },
        },
        "required": ["summary", "edits"],
    }

    system_instruction = (
        "You are a senior TypeScript maintainer implementing a clean, minimal, idiomatic reference solution "
        "in the target repository. Preserve existing exports and formatting, avoid breaking existing callers, "
        "and return complete valid TypeScript file contents for each modified file."
    )

    result, used_model = generate_structured_json(
        prompt=prompt,
        system_instruction=system_instruction,
        response_schema=schema,
    )

    edits = result.get("edits", [])
    if not edits:
        raise RuntimeError("Reference solution generation returned zero file edits.")

    modified_files: list[str] = []
    for edit in edits:
        rel_path = edit["file_path"].strip().lstrip("./")
        target = (worktree_dir / rel_path).resolve()
        if not str(target).startswith(str(worktree_dir) + os.sep):
            raise ValueError(f"Unsafe file path '{rel_path}' outside worktree.")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(edit["updated_content"], encoding="utf-8")
        modified_files.append(rel_path)

    _run_git(["git", "add", *modified_files], cwd=worktree_dir)
    rc_diff, patch_diff, diff_err = _run_git(
        ["git", "diff", "--cached", "--no-color"], cwd=worktree_dir
    )
    if rc_diff != 0 or not patch_diff.strip():
        raise RuntimeError(
            f"Reference solution produced an empty or invalid git diff: {diff_err}"
        )

    patch_sha = hashlib.sha256(patch_diff.encode("utf-8")).hexdigest()

    # Verify patch applies cleanly to a clean baseline via git apply --check on base repo
    # Note: we check inside a detached temp worktree or --check against index without touching base working tree
    check_wt = (WORKTREES_DIR / f"{task.task_id}-patchcheck").resolve()
    applies_cleanly = False
    try:
        ensure_worktree(
            repo_dir=repo_dir,
            worktree_dir=check_wt,
            commit_sha=task.baseline_commit_sha,
        )
        patch_tmp = check_wt / ".taskforge_check.patch"
        patch_tmp.write_text(patch_diff, encoding="utf-8")
        rc_apply, _, _ = _run_git(["git", "apply", "--check", str(patch_tmp)], cwd=check_wt)
        applies_cleanly = rc_apply == 0
    finally:
        _run_git(["git", "worktree", "remove", "--force", str(check_wt)], cwd=repo_dir)
        if check_wt.exists():
            shutil.rmtree(check_wt, ignore_errors=True)

    # Commit the solution inside the isolated worktree branch
    _run_git(
        [
            "git",
            "-c",
            "user.name=ZOD TASKFORGE AI",
            "-c",
            "user.email=taskforge@example.com",
            "commit",
            "-m",
            f"Reference solution for {task.task_id}",
        ],
        cwd=worktree_dir,
    )
    rc_sha, sol_sha_out, _ = _run_git(["git", "rev-parse", "HEAD"], cwd=worktree_dir)
    solution_commit_sha = sol_sha_out.strip() if rc_sha == 0 else None

    sol = ReferenceSolution(
        task_db_id=task.id,
        worktree_path=str(worktree_dir),
        branch_name=branch_name,
        baseline_commit_sha=task.baseline_commit_sha,
        solution_commit_sha=solution_commit_sha,
        patch_sha256=patch_sha,
        patch_diff=patch_diff,
        modified_files=modified_files,
        summary=result.get("summary", "").strip(),
        generation_model=used_model,
        applies_cleanly=applies_cleanly,
        tests_passed=False,
        test_summary={},
    )
    db.add(sol)
    task.status = "SOLUTION_CREATED"
    db.commit()
    db.refresh(sol)

    elapsed_ms = int((time.monotonic() - started) * 1000)
    db.add(
        ExecutionRun(
            task_id=task.task_id,
            stage="reference_solution",
            command=f"git worktree add -b {branch_name} ... {task.baseline_commit_sha}",
            status="SUCCESS" if applies_cleanly else "NEEDS_REVIEW",
            exit_code=0 if applies_cleanly else 1,
            duration_ms=elapsed_ms,
            output_log=f"Created isolated worktree {worktree_dir} | patch sha256={patch_sha[:12]} | files={modified_files}",
            details={"solution_id": sol.id, "applies_cleanly": applies_cleanly},
        )
    )
    db.commit()
    return sol
