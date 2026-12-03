from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.config import WORKTREES_DIR
from app.models.db_models import (
    ExecutionRun,
    GeneratedTask,
    ReferenceSolution,
    Repository,
    RepositorySnapshot,
    TestResult,
)
from app.services.gemini_client import generate_structured_json
from app.services.reference_solution import ensure_worktree


def _find_related_existing_tests(
    task: GeneratedTask, snapshot: RepositorySnapshot | None
) -> list[str]:
    if not snapshot or not snapshot.test_files:
        return []
    relevant_stems = {
        Path(f).stem.lower().replace(".test", "") for f in (task.relevant_files or [])
    }
    matched: list[str] = []
    for tf in snapshot.test_files:
        stem = Path(tf).stem.lower().replace(".test", "").replace(".spec", "")
        if stem in relevant_stems or any(s in stem for s in relevant_stems if len(s) > 3):
            matched.append(tf)
    if not matched:
        # Pick a representative Zod core test if available
        zod_tests = [
            tf for tf in snapshot.test_files if tf.startswith("packages/zod/src/")
        ]
        matched = zod_tests[:2] if zod_tests else snapshot.test_files[:2]
    return matched[:3]


def _resolve_vitest_runner(worktree_dir: Path) -> list[str]:
    local_vitest = worktree_dir / "node_modules" / ".bin" / "vitest"
    if local_vitest.exists():
        return [str(local_vitest), "run"]
    bun_bin = shutil.which("bun")
    if bun_bin:
        return [bun_bin, "x", "vitest", "run"]
    npx_bin = shutil.which("npx")
    if npx_bin:
        return [npx_bin, "--no-install", "vitest", "run"]
    raise RuntimeError("Vitest runner not found. Ensure repository dependencies are installed.")


def _run_vitest(
    worktree_dir: Path, test_rel_paths: list[str], timeout: int = 180
) -> tuple[int, str, int]:
    runner = _resolve_vitest_runner(worktree_dir)
    cmd = [*runner, "--reporter=verbose", *test_rel_paths]
    started = time.monotonic()
    env = os.environ.copy()
    env["CI"] = "1"
    env["NO_COLOR"] = "1"
    proc = subprocess.run(
        cmd,
        cwd=str(worktree_dir),
        capture_output=True,
        text=True,
        timeout=timeout,
        env=env,
        shell=False,
    )
    elapsed_ms = int((time.monotonic() - started) * 1000)
    combined = (proc.stdout + "\n" + proc.stderr).strip()
    return proc.returncode, combined[:25000], elapsed_ms


def generate_and_run_tests(db: Session, *, task_id: str) -> TestResult:
    task = db.query(GeneratedTask).filter(GeneratedTask.task_id == task_id).first()
    if not task:
        raise ValueError(f"Task '{task_id}' not found.")

    sol = (
        db.query(ReferenceSolution)
        .filter(ReferenceSolution.task_db_id == task.id)
        .order_by(ReferenceSolution.id.desc())
        .first()
    )
    if not sol:
        raise ValueError(
            "Create a reference solution for this task before running automated test generation & verification."
        )

    repo = db.query(Repository).filter(Repository.id == task.repository_id).first()
    if not repo:
        raise ValueError("Parent repository not found.")
    snapshot = (
        db.query(RepositorySnapshot)
        .filter(RepositorySnapshot.id == task.snapshot_id)
        .first()
    )

    repo_dir = Path(repo.local_path)
    sol_wt = Path(sol.worktree_path)
    if not sol_wt.exists():
        raise ValueError(f"Reference solution worktree '{sol_wt}' is missing.")

    existing_tests = _find_related_existing_tests(task, snapshot)

    # Read a sample existing test and the modified files in the reference worktree
    sample_test_snippet = ""
    if existing_tests:
        sample_p = sol_wt / existing_tests[0]
        if sample_p.is_file():
            sample_test_snippet = sample_p.read_text(encoding="utf-8", errors="replace")[:3000]

    target_dir = Path(task.relevant_files[0]).parent if task.relevant_files else Path("packages/zod/src")
    generated_test_rel = (target_dir / f"{task.task_id}.test.ts").as_posix()

    file_context = []
    for rel in task.relevant_files:
        p = sol_wt / rel
        if p.is_file():
            file_context.append(
                f"### {rel} (relative import from test file: ./{Path(rel).stem})\n```ts\n"
                + p.read_text(encoding="utf-8", errors="replace")[:6500]
                + "\n```"
            )

    prompt = (
        f"Write a thorough Vitest TypeScript test file placed at '{generated_test_rel}' to verify "
        f"the task '{task.title}'.\n\n"
        f"Problem Description:\n{task.problem_description}\n\n"
        f"Acceptance Criteria:\n"
        + "\n".join(f"- {c}" for c in task.acceptance_criteria)
        + f"\n\nExpected Behavior:\n{task.expected_behavior}\n\n"
        + "Test Requirements:\n"
        + "\n".join(f"- {t}" for t in task.test_requirements)
        + "\n\nCRITICAL TEST DESIGN RULES:\n"
        "1. Import directly from the local relative module(s) (e.g. `./foo.js` or `./foo` matching the existing test style below) so tests run directly against the source file.\n"
        "2. The test suite MUST FAIL on the original baseline commit (before the task change) and PASS on the reference implementation.\n"
        "3. Include primary functional tests, edge-case assertions, and regression checks.\n"
        "4. Use Vitest APIs (`import { describe, expect, test } from 'vitest'`).\n\n"
        + (f"Existing test style sample ({existing_tests[0]}):\n```ts\n{sample_test_snippet}\n```\n\n" if sample_test_snippet else "")
        + "\n\n".join(file_context)
    )

    schema = {
        "type": "OBJECT",
        "properties": {
            "test_code": {"type": "STRING"},
            "assertions_summary": {"type": "STRING"},
        },
        "required": ["test_code", "assertions_summary"],
    }

    system_instruction = (
        "You are a TypeScript automated testing specialist writing Vitest unit and regression tests. "
        "Produce valid, runnable TypeScript Vitest tests without mock stubs or trivial always-true assertions."
    )

    result, _ = generate_structured_json(
        prompt=prompt,
        system_instruction=system_instruction,
        response_schema=schema,
    )
    test_code = result["test_code"]

    # 1. Run generated tests against clean baseline worktree
    base_wt = (WORKTREES_DIR / f"{task.task_id}-base").resolve()
    ensure_worktree(
        repo_dir=repo_dir,
        worktree_dir=base_wt,
        commit_sha=task.baseline_commit_sha,
    )
    total_ms = 0
    try:
        base_test_abs = (base_wt / generated_test_rel).resolve()
        if not str(base_test_abs).startswith(str(base_wt) + os.sep):
            raise ValueError("Unsafe test path.")
        base_test_abs.parent.mkdir(parents=True, exist_ok=True)
        base_test_abs.write_text(test_code, encoding="utf-8")
        base_rc, base_out, base_ms = _run_vitest(base_wt, [generated_test_rel])
        total_ms += base_ms
    finally:
        subprocess.run(
            ["git", "worktree", "remove", "--force", str(base_wt)],
            cwd=str(repo_dir),
            capture_output=True,
            shell=False,
        )
        if base_wt.exists():
            shutil.rmtree(base_wt, ignore_errors=True)

    # 2. Run generated tests against reference solution worktree
    sol_test_abs = (sol_wt / generated_test_rel).resolve()
    if not str(sol_test_abs).startswith(str(sol_wt) + os.sep):
        raise ValueError("Unsafe solution test path.")
    sol_test_abs.parent.mkdir(parents=True, exist_ok=True)
    sol_test_abs.write_text(test_code, encoding="utf-8")
    ref_rc, ref_out, ref_ms = _run_vitest(sol_wt, [generated_test_rel])
    total_ms += ref_ms

    # 3. Run existing regression tests in reference solution worktree
    if existing_tests:
        reg_rc, reg_out, reg_ms = _run_vitest(sol_wt, existing_tests)
        total_ms += reg_ms
    else:
        reg_rc, reg_out = 0, "No matching existing test files detected in repository."

    # Remove untracked test file from sol_wt after capture so worktree git diff stays clean
    if sol_test_abs.exists():
        sol_test_abs.unlink()

    baseline_passed = base_rc == 0
    reference_passed = ref_rc == 0
    regression_passed = reg_rc == 0
    baseline_failed_as_expected = not baseline_passed and reference_passed

    test_row = TestResult(
        task_db_id=task.id,
        test_file_path=generated_test_rel,
        test_code=test_code,
        existing_test_files=existing_tests,
        baseline_exit_code=base_rc,
        baseline_output=base_out,
        baseline_passed=baseline_passed,
        reference_exit_code=ref_rc,
        reference_output=ref_out,
        reference_passed=reference_passed,
        regression_exit_code=reg_rc,
        regression_output=reg_out,
        regression_passed=regression_passed,
        baseline_failed_as_expected=baseline_failed_as_expected,
        duration_ms=total_ms,
    )
    db.add(test_row)

    sol.tests_passed = reference_passed and regression_passed
    sol.test_summary = {
        "baseline_exit_code": base_rc,
        "reference_exit_code": ref_rc,
        "regression_exit_code": reg_rc,
        "baseline_failed_as_expected": baseline_failed_as_expected,
    }
    task.status = "TESTS_PASSED" if sol.tests_passed else "TESTS_FAILED"
    db.commit()
    db.refresh(test_row)

    db.add(
        ExecutionRun(
            task_id=task.task_id,
            stage="test_execution",
            command=f"vitest run {generated_test_rel} (baseline vs reference + regression)",
            status="SUCCESS" if (reference_passed and regression_passed) else "FAILED",
            exit_code=ref_rc,
            duration_ms=total_ms,
            output_log=(
                f"[BASELINE exit={base_rc}]\n{base_out[:4000]}\n\n"
                f"[REFERENCE exit={ref_rc}]\n{ref_out[:4000]}\n\n"
                f"[REGRESSION exit={reg_rc}]\n{reg_out[:4000]}"
            ),
            details={
                "baseline_exit_code": base_rc,
                "reference_exit_code": ref_rc,
                "regression_exit_code": reg_rc,
                "baseline_failed_as_expected": baseline_failed_as_expected,
            },
        )
    )
    db.commit()
    return test_row
