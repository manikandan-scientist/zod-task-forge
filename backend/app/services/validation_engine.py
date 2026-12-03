from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.models.db_models import (
    ExecutionRun,
    GeneratedTask,
    HarborPackage,
    ReferenceSolution,
    Repository,
    RepositorySnapshot,
    TestResult,
    ValidationReport,
)
from app.services.harbor_adapter import check_docker_available
from app.services.quality_scorer import SCORING_METHODOLOGY, compute_quality_score


def validate_task(db: Session, *, task_id: str) -> ValidationReport:
    task = db.query(GeneratedTask).filter(GeneratedTask.task_id == task_id).first()
    if not task:
        raise ValueError(f"Task '{task_id}' not found.")

    repo = db.query(Repository).filter(Repository.id == task.repository_id).first()
    snapshot = (
        db.query(RepositorySnapshot)
        .filter(RepositorySnapshot.id == task.snapshot_id)
        .first()
    )
    sol = (
        db.query(ReferenceSolution)
        .filter(ReferenceSolution.task_db_id == task.id)
        .order_by(ReferenceSolution.id.desc())
        .first()
    )
    test_res = (
        db.query(TestResult)
        .filter(TestResult.task_db_id == task.id)
        .order_by(TestResult.id.desc())
        .first()
    )
    harbor_pkg = (
        db.query(HarborPackage)
        .filter(HarborPackage.task_db_id == task.id)
        .order_by(HarborPackage.id.desc())
        .first()
    )

    repo_dir = Path(repo.local_path) if repo else Path("")
    repo_exists = bool(repo and (repo_dir / ".git").exists())

    # Check 2: baseline commit valid
    commit_valid = False
    if repo_exists:
        proc = subprocess.run(
            ["git", "cat-file", "-e", f"{task.baseline_commit_sha}^{{commit}}"],
            cwd=str(repo_dir),
            capture_output=True,
            shell=False,
        )
        commit_valid = proc.returncode == 0

    # Check 3: referenced files exist
    files_exist = bool(task.relevant_files) and repo_exists and all(
        (repo_dir / rel).is_file() for rel in task.relevant_files
    )

    # Check 4: referenced symbols exist in snapshot AST or file contents
    known_symbols = {s["name"] for s in (snapshot.exported_symbols or [])} if snapshot else set()
    file_blob = ""
    if files_exist:
        for rel in task.relevant_files:
            file_blob += (repo_dir / rel).read_text(encoding="utf-8", errors="replace")
    symbols_exist = bool(task.target_symbols) and all(
        (sym in known_symbols) or (sym in file_blob) for sym in task.target_symbols
    )

    # Check 5: task instructions clear and no solution leak
    desc_ok = len((task.problem_description or "").strip()) >= 60
    no_leak = True
    if sol and sol.patch_diff:
        added_lines = [
            ln[1:].strip()
            for ln in sol.patch_diff.splitlines()
            if ln.startswith("+") and not ln.startswith("+++") and len(ln.strip()) > 25
        ]
        if any(line in task.problem_description for line in added_lines[:5]):
            no_leak = False

    # Check 6: acceptance criteria testable
    criteria_ok = len(task.acceptance_criteria or []) >= 2 and len(task.test_requirements or []) >= 1

    # Check 7: runtime dependencies available
    node_ok = shutil.which("node") is not None
    vitest_ok = bool(repo_exists and (repo_dir / "node_modules" / ".bin" / "vitest").exists())

    # Check 8: reference solution applies cleanly
    sol_applies = bool(sol and sol.applies_cleanly and sol.patch_diff.strip())

    # Check 9: tests executed and verified baseline vs reference
    tests_verified = bool(
        test_res
        and test_res.reference_passed
        and test_res.baseline_failed_as_expected
    )

    # Check 10: regression checks passed
    regression_ok = bool(test_res and test_res.regression_passed)

    # Check 11: Harbor package structure & lint valid
    harbor_valid = bool(harbor_pkg and harbor_pkg.lint_passed)

    # Check 12: reproducibility & Docker verification
    docker_ok, docker_msg = check_docker_available()
    reproducible = bool(
        commit_valid
        and sol_applies
        and harbor_valid
        and (not docker_ok or (harbor_pkg and harbor_pkg.execution_status == "EXECUTED_PASSED"))
    )

    checks: list[dict[str, Any]] = [
        {"name": "source_repository_exists", "passed": repo_exists, "detail": str(repo_dir) if repo_exists else "Repository not cloned"},
        {"name": "baseline_commit_valid", "passed": commit_valid, "detail": task.baseline_commit_sha},
        {"name": "referenced_files_exist", "passed": files_exist, "detail": f"{len(task.relevant_files or [])} file(s)"},
        {"name": "referenced_symbols_exist", "passed": symbols_exist, "detail": f"{len(task.target_symbols or [])} symbol(s)"},
        {"name": "instructions_clear_no_leak", "passed": desc_ok and no_leak, "detail": "Clear without patch leak" if (desc_ok and no_leak) else "Insufficient description or patch leak"},
        {"name": "acceptance_criteria_testable", "passed": criteria_ok, "detail": f"{len(task.acceptance_criteria or [])} criteria"},
        {"name": "dependencies_available", "passed": node_ok and vitest_ok, "detail": f"node={node_ok}, vitest={vitest_ok}"},
        {"name": "reference_solution_applies_cleanly", "passed": sol_applies, "detail": f"patch_sha={sol.patch_sha256[:12]}" if sol else "No reference solution"},
        {"name": "tests_execute_and_discriminate", "passed": tests_verified, "detail": f"base_exit={test_res.baseline_exit_code}, ref_exit={test_res.reference_exit_code}" if test_res else "Tests not executed"},
        {"name": "regression_checks_pass", "passed": regression_ok, "detail": f"reg_exit={test_res.regression_exit_code}" if test_res else "Not executed"},
        {"name": "harbor_package_valid", "passed": harbor_valid, "detail": f"lint_passed={harbor_pkg.lint_passed}" if harbor_pkg else "Not packaged"},
        {"name": "reproducibility_verified", "passed": reproducible, "detail": f"Docker={'available' if docker_ok else 'unavailable (' + docker_msg + ')'}"},
    ]

    passed_count = sum(1 for c in checks if c["passed"])
    total_count = len(checks)

    hard_failures = not (repo_exists and commit_valid and files_exist and symbols_exist and desc_ok and no_leak)
    if sol is not None and not sol.applies_cleanly:
        hard_failures = True
    if test_res is not None and (not test_res.reference_passed or not test_res.regression_passed):
        hard_failures = True

    if hard_failures:
        final_status = "FAILED"
    elif (
        sol_applies
        and tests_verified
        and regression_ok
        and harbor_valid
        and reproducible
    ):
        final_status = "PASSED"
    else:
        final_status = "NEEDS_REVIEW"

    overall_score, dimensions = compute_quality_score(
        task=task,
        checks=checks,
        solution=sol,
        test_result=test_res,
        harbor_pkg=harbor_pkg,
    )

    summary = (
        f"Validation {final_status}: {passed_count}/{total_count} checks passed "
        f"(overall quality score {overall_score}/100)."
    )
    if test_res and not test_res.baseline_failed_as_expected and test_res.reference_passed:
        summary += " Note: baseline tests also exited 0; review test assertions so baseline fails before fix."
    if not docker_ok:
        summary += " Live Docker/Harbor execution unverified in sandbox."

    report = ValidationReport(
        task_db_id=task.id,
        status=final_status,
        checks=checks,
        passed_checks=passed_count,
        total_checks=total_count,
        overall_quality_score=overall_score,
        quality_dimensions=dimensions,
        scoring_methodology=SCORING_METHODOLOGY,
        summary=summary,
    )
    db.add(report)
    task.status = final_status
    db.commit()
    db.refresh(report)

    db.add(
        ExecutionRun(
            task_id=task.task_id,
            stage="task_validation",
            command=f"validate_task {task.task_id}",
            status=final_status,
            exit_code=0 if final_status == "PASSED" else 1,
            duration_ms=0,
            output_log=summary,
            details={"passed_checks": passed_count, "total_checks": total_count, "score": overall_score},
        )
    )
    db.commit()
    return report
