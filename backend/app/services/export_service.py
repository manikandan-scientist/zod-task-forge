from __future__ import annotations

import json
import tarfile
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.config import EXPORTS_DIR
from app.models.db_models import (
    GeneratedTask,
    HarborPackage,
    ReferenceSolution,
    TestResult,
    ValidationReport,
)


def serialize_task_bundle(db: Session, task: GeneratedTask) -> dict[str, Any]:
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
    pkg = (
        db.query(HarborPackage)
        .filter(HarborPackage.task_db_id == task.id)
        .order_by(HarborPackage.id.desc())
        .first()
    )
    val = (
        db.query(ValidationReport)
        .filter(ValidationReport.task_db_id == task.id)
        .order_by(ValidationReport.id.desc())
        .first()
    )

    return {
        "task": {
            "task_id": task.task_id,
            "title": task.title,
            "repository_name": task.repository_name,
            "baseline_commit_sha": task.baseline_commit_sha,
            "category": task.category,
            "difficulty": task.difficulty,
            "problem_description": task.problem_description,
            "relevant_files": task.relevant_files,
            "target_symbols": task.target_symbols,
            "implementation_requirements": task.implementation_requirements,
            "acceptance_criteria": task.acceptance_criteria,
            "expected_behavior": task.expected_behavior,
            "test_requirements": task.test_requirements,
            "grounding_verified": task.grounding_verified,
            "status": task.status,
            "created_at": task.created_at.isoformat() if task.created_at else None,
        },
        "reference_solution": {
            "branch_name": sol.branch_name,
            "solution_commit_sha": sol.solution_commit_sha,
            "patch_sha256": sol.patch_sha256,
            "modified_files": sol.modified_files,
            "applies_cleanly": sol.applies_cleanly,
            "tests_passed": sol.tests_passed,
            "summary": sol.summary,
            "patch_diff": sol.patch_diff,
        }
        if sol
        else None,
        "test_result": {
            "test_file_path": test_res.test_file_path,
            "existing_test_files": test_res.existing_test_files,
            "baseline_exit_code": test_res.baseline_exit_code,
            "baseline_passed": test_res.baseline_passed,
            "reference_exit_code": test_res.reference_exit_code,
            "reference_passed": test_res.reference_passed,
            "regression_exit_code": test_res.regression_exit_code,
            "regression_passed": test_res.regression_passed,
            "baseline_failed_as_expected": test_res.baseline_failed_as_expected,
            "duration_ms": test_res.duration_ms,
        }
        if test_res
        else None,
        "harbor_package": {
            "package_name": pkg.package_name,
            "harbor_version": pkg.harbor_version,
            "schema_version": pkg.schema_version,
            "lint_passed": pkg.lint_passed,
            "lint_findings": pkg.lint_findings,
            "docker_available": pkg.docker_available,
            "execution_status": pkg.execution_status,
            "files_manifest": pkg.files_manifest,
        }
        if pkg
        else None,
        "validation_report": {
            "status": val.status,
            "passed_checks": val.passed_checks,
            "total_checks": val.total_checks,
            "overall_quality_score": val.overall_quality_score,
            "quality_dimensions": val.quality_dimensions,
            "checks": val.checks,
            "summary": val.summary,
        }
        if val
        else None,
    }


def export_collection_json(db: Session, task_ids: list[str] | None = None) -> dict[str, Any]:
    q = db.query(GeneratedTask).order_by(GeneratedTask.created_at.desc())
    if task_ids:
        q = q.filter(GeneratedTask.task_id.in_(task_ids))
    tasks = q.all()
    bundles = [serialize_task_bundle(db, t) for t in tasks]
    payload = {
        "platform": "ZOD TASKFORGE AI",
        "harbor_version": "0.25.0",
        "task_count": len(bundles),
        "tasks": bundles,
    }
    out_path = EXPORTS_DIR / "taskforge_collection_export.json"
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def export_harbor_tarball(db: Session, task_id: str) -> Path:
    task = db.query(GeneratedTask).filter(GeneratedTask.task_id == task_id).first()
    if not task:
        raise ValueError(f"Task '{task_id}' not found.")
    pkg = (
        db.query(HarborPackage)
        .filter(HarborPackage.task_db_id == task.id)
        .order_by(HarborPackage.id.desc())
        .first()
    )
    if not pkg:
        raise ValueError(f"No Harbor package exists for task '{task_id}'.")

    pkg_dir = Path(pkg.package_dir)
    if not pkg_dir.is_dir():
        raise ValueError(f"Harbor package directory '{pkg_dir}' is missing on disk.")

    tar_path = (EXPORTS_DIR / f"{task.task_id}-harbor-v0.25.0.tar.gz").resolve()
    with tarfile.open(tar_path, "w:gz") as tar:
        tar.add(pkg_dir, arcname=pkg_dir.name)
    return tar_path
