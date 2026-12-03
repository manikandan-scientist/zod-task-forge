from __future__ import annotations

import os
import shutil
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import DEFAULT_GEMINI_MODEL, DEFAULT_REPO_URL, HARBOR_PINNED_VERSION
from app.database import get_db
from app.models.db_models import (
    AppSettings,
    ExecutionRun,
    GeneratedTask,
    HarborPackage,
    ReferenceSolution,
    Repository,
    RepositorySnapshot,
    TestResult,
    ValidationReport,
)
from app.schemas.api_schemas import (
    AnalyzeRepoRequest,
    CloneRepoRequest,
    EnvironmentCapabilities,
    ExportCollectionRequest,
    GenerateTaskRequest,
    HarborExecuteRequest,
    HarborPackageRequest,
    HealthResponse,
    SettingsUpdateRequest,
    VerifyCommitRequest,
)
from app.services.export_service import (
    export_collection_json,
    export_harbor_tarball,
    serialize_task_bundle,
)
from app.services.gemini_client import is_gemini_configured
from app.services.harbor_adapter import (
    check_docker_available,
    execute_harbor_package,
    generate_harbor_package,
    get_harbor_cli_version,
)
from app.services.quality_scorer import SCORING_METHODOLOGY
from app.services.reference_solution import create_reference_solution
from app.services.repository_analyzer import (
    analyze_repository,
    clone_or_update_repository,
    verify_commit,
)
from app.services.task_generator import generate_tasks
from app.services.test_generator import generate_and_run_tests
from app.services.validation_engine import validate_task

router = APIRouter(prefix="/api")


def _capabilities() -> EnvironmentCapabilities:
    docker_ok, _ = check_docker_available()
    harbor_ver = get_harbor_cli_version()
    return EnvironmentCapabilities(
        git_available=shutil.which("git") is not None,
        node_available=shutil.which("node") is not None,
        bun_available=shutil.which("bun") is not None,
        npm_available=shutil.which("npm") is not None,
        docker_available=docker_ok,
        harbor_cli_available=harbor_ver is not None,
        harbor_version=harbor_ver,
        gemini_configured=is_gemini_configured(),
        gemini_model=os.getenv("TASKFORGE_GEMINI_MODEL", DEFAULT_GEMINI_MODEL),
        timestamp=datetime.now(timezone.utc),
    )


@router.get("/health", response_model=HealthResponse)
def health(db: Session = Depends(get_db)) -> HealthResponse:
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False
    return HealthResponse(
        status="ok" if db_ok else "degraded",
        database_connected=db_ok,
        capabilities=_capabilities(),
    )


@router.get("/dashboard/overview")
def dashboard_overview(db: Session = Depends(get_db)) -> dict[str, Any]:
    repos = db.query(Repository).count()
    snapshots = db.query(RepositorySnapshot).count()
    tasks = db.query(GeneratedTask).order_by(GeneratedTask.created_at.desc()).all()
    solutions = db.query(ReferenceSolution).count()
    test_results = db.query(TestResult).all()
    harbor_pkgs = db.query(HarborPackage).all()
    reports = db.query(ValidationReport).all()
    recent_runs = (
        db.query(ExecutionRun)
        .order_by(ExecutionRun.created_at.desc())
        .limit(12)
        .all()
    )

    passed_reports = [r for r in reports if r.status == "PASSED"]
    failed_reports = [r for r in reports if r.status == "FAILED"]
    review_reports = [r for r in reports if r.status == "NEEDS_REVIEW"]
    avg_quality = (
        round(sum(r.overall_quality_score for r in reports) / len(reports), 2)
        if reports
        else None
    )

    category_breakdown: dict[str, int] = {}
    difficulty_breakdown: dict[str, int] = {}
    for t in tasks:
        category_breakdown[t.category] = category_breakdown.get(t.category, 0) + 1
        difficulty_breakdown[t.difficulty] = difficulty_breakdown.get(t.difficulty, 0) + 1

    latest_repo = db.query(Repository).order_by(Repository.id.desc()).first()
    latest_snapshot = (
        db.query(RepositorySnapshot).order_by(RepositorySnapshot.id.desc()).first()
    )

    return {
        "capabilities": _capabilities().model_dump(),
        "counts": {
            "repositories": repos,
            "snapshots": snapshots,
            "tasks": len(tasks),
            "reference_solutions": solutions,
            "test_runs": len(test_results),
            "tests_passed": sum(1 for tr in test_results if tr.reference_passed and tr.regression_passed),
            "harbor_packages": len(harbor_pkgs),
            "harbor_lint_passed": sum(1 for hp in harbor_pkgs if hp.lint_passed),
            "validation_passed": len(passed_reports),
            "validation_failed": len(failed_reports),
            "validation_needs_review": len(review_reports),
            "average_quality_score": avg_quality,
        },
        "active_repository": {
            "id": latest_repo.id,
            "name": latest_repo.name,
            "repo_url": latest_repo.repo_url,
            "baseline_commit_sha": latest_repo.baseline_commit_sha,
            "baseline_verified": latest_repo.baseline_verified,
        }
        if latest_repo
        else None,
        "latest_snapshot": {
            "id": latest_snapshot.id,
            "commit_sha": latest_snapshot.commit_sha,
            "ts_file_count": latest_snapshot.ts_file_count,
            "test_file_count": latest_snapshot.test_file_count,
            "symbol_count": latest_snapshot.symbol_count,
            "ts_compiler_available": latest_snapshot.ts_compiler_available,
        }
        if latest_snapshot
        else None,
        "category_breakdown": [
            {"category": k, "count": v} for k, v in category_breakdown.items()
        ],
        "difficulty_breakdown": [
            {"difficulty": k, "count": v} for k, v in difficulty_breakdown.items()
        ],
        "recent_runs": [
            {
                "id": r.id,
                "task_id": r.task_id,
                "stage": r.stage,
                "status": r.status,
                "exit_code": r.exit_code,
                "duration_ms": r.duration_ms,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in recent_runs
        ],
    }


@router.get("/repositories")
def list_repositories(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    repos = db.query(Repository).order_by(Repository.id.desc()).all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "repo_url": r.repo_url,
            "local_path": r.local_path,
            "default_branch": r.default_branch,
            "baseline_commit_sha": r.baseline_commit_sha,
            "baseline_verified": r.baseline_verified,
            "last_cloned_at": r.last_cloned_at.isoformat() if r.last_cloned_at else None,
            "snapshot_count": len(r.snapshots),
        }
        for r in repos
    ]


@router.post("/repositories/clone")
def api_clone_repository(
    payload: CloneRepoRequest, db: Session = Depends(get_db)
) -> dict[str, Any]:
    try:
        repo = clone_or_update_repository(
            db,
            repo_url=payload.repo_url,
            branch=payload.branch,
            baseline_commit_sha=payload.baseline_commit_sha,
            install_dependencies=payload.install_dependencies,
        )
        return {
            "id": repo.id,
            "name": repo.name,
            "repo_url": repo.repo_url,
            "local_path": repo.local_path,
            "default_branch": repo.default_branch,
            "baseline_commit_sha": repo.baseline_commit_sha,
            "baseline_verified": repo.baseline_verified,
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/repositories/verify-commit")
def api_verify_commit(
    payload: VerifyCommitRequest, db: Session = Depends(get_db)
) -> dict[str, Any]:
    try:
        return verify_commit(
            db, repository_id=payload.repository_id, commit_sha=payload.commit_sha
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/repositories/analyze")
def api_analyze_repository(
    payload: AnalyzeRepoRequest, db: Session = Depends(get_db)
) -> dict[str, Any]:
    try:
        snap = analyze_repository(
            db, repository_id=payload.repository_id, commit_sha=payload.commit_sha
        )
        return _serialize_snapshot(snap)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/repositories/snapshots")
def list_snapshots(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    snaps = (
        db.query(RepositorySnapshot)
        .order_by(RepositorySnapshot.created_at.desc())
        .all()
    )
    return [_serialize_snapshot(s) for s in snaps]


def _serialize_snapshot(s: RepositorySnapshot) -> dict[str, Any]:
    return {
        "id": s.id,
        "repository_id": s.repository_id,
        "commit_sha": s.commit_sha,
        "commit_message": s.commit_message,
        "commit_author": s.commit_author,
        "commit_date": s.commit_date,
        "total_files": s.total_files,
        "ts_file_count": s.ts_file_count,
        "test_file_count": s.test_file_count,
        "symbol_count": s.symbol_count,
        "ts_compiler_available": s.ts_compiler_available,
        "package_info": s.package_info,
        "directory_tree": s.directory_tree,
        "source_files": s.source_files,
        "test_files": s.test_files,
        "exported_symbols": s.exported_symbols,
        "created_at": s.created_at.isoformat() if s.created_at else None,
    }


@router.post("/tasks/generate")
def api_generate_tasks(
    payload: GenerateTaskRequest, db: Session = Depends(get_db)
) -> dict[str, Any]:
    try:
        tasks = generate_tasks(
            db,
            snapshot_id=payload.snapshot_id,
            category=payload.category,
            difficulty=payload.difficulty,
            count=payload.count,
            focus_file=payload.focus_file,
            custom_guidance=payload.custom_guidance,
        )
        return {
            "generated_count": len(tasks),
            "tasks": [serialize_task_bundle(db, t)["task"] for t in tasks],
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/tasks")
def list_tasks(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    tasks = db.query(GeneratedTask).order_by(GeneratedTask.created_at.desc()).all()
    return [serialize_task_bundle(db, t) for t in tasks]


@router.get("/tasks/{task_id}")
def get_task_detail(task_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    task = db.query(GeneratedTask).filter(GeneratedTask.task_id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail=f"Task '{task_id}' not found.")
    return serialize_task_bundle(db, task)


@router.post("/tasks/{task_id}/reference-solution")
def api_create_reference_solution(
    task_id: str, db: Session = Depends(get_db)
) -> dict[str, Any]:
    try:
        sol = create_reference_solution(db, task_id=task_id)
        return {
            "id": sol.id,
            "task_id": task_id,
            "worktree_path": sol.worktree_path,
            "branch_name": sol.branch_name,
            "baseline_commit_sha": sol.baseline_commit_sha,
            "solution_commit_sha": sol.solution_commit_sha,
            "patch_sha256": sol.patch_sha256,
            "patch_diff": sol.patch_diff,
            "modified_files": sol.modified_files,
            "summary": sol.summary,
            "applies_cleanly": sol.applies_cleanly,
            "tests_passed": sol.tests_passed,
            "created_at": sol.created_at.isoformat() if sol.created_at else None,
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/solutions")
def list_solutions(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    sols = (
        db.query(ReferenceSolution)
        .order_by(ReferenceSolution.created_at.desc())
        .all()
    )
    out = []
    for s in sols:
        out.append(
            {
                "id": s.id,
                "task_id": s.task.task_id if s.task else None,
                "task_title": s.task.title if s.task else None,
                "worktree_path": s.worktree_path,
                "branch_name": s.branch_name,
                "baseline_commit_sha": s.baseline_commit_sha,
                "solution_commit_sha": s.solution_commit_sha,
                "patch_sha256": s.patch_sha256,
                "patch_diff": s.patch_diff,
                "modified_files": s.modified_files,
                "summary": s.summary,
                "applies_cleanly": s.applies_cleanly,
                "tests_passed": s.tests_passed,
                "test_summary": s.test_summary,
                "created_at": s.created_at.isoformat() if s.created_at else None,
            }
        )
    return out


@router.post("/tasks/{task_id}/tests/run")
def api_run_tests(task_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        tr = generate_and_run_tests(db, task_id=task_id)
        return _serialize_test_result(tr, task_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/tests")
def list_test_results(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.query(TestResult).order_by(TestResult.created_at.desc()).all()
    return [
        _serialize_test_result(r, r.task.task_id if r.task else None, r.task.title if r.task else None)
        for r in rows
    ]


def _serialize_test_result(
    r: TestResult, task_id: str | None, task_title: str | None = None
) -> dict[str, Any]:
    return {
        "id": r.id,
        "task_id": task_id,
        "task_title": task_title,
        "test_file_path": r.test_file_path,
        "test_code": r.test_code,
        "existing_test_files": r.existing_test_files,
        "baseline_exit_code": r.baseline_exit_code,
        "baseline_output": r.baseline_output,
        "baseline_passed": r.baseline_passed,
        "reference_exit_code": r.reference_exit_code,
        "reference_output": r.reference_output,
        "reference_passed": r.reference_passed,
        "regression_exit_code": r.regression_exit_code,
        "regression_output": r.regression_output,
        "regression_passed": r.regression_passed,
        "baseline_failed_as_expected": r.baseline_failed_as_expected,
        "duration_ms": r.duration_ms,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


@router.post("/harbor/package")
def api_create_harbor_package(
    payload: HarborPackageRequest, db: Session = Depends(get_db)
) -> dict[str, Any]:
    try:
        pkg = generate_harbor_package(
            db,
            task_id=payload.task_id,
            verifier_mode=payload.verifier_mode,
            author_name=payload.author_name,
            author_email=payload.author_email,
        )
        return _serialize_harbor_pkg(pkg, payload.task_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/harbor/execute")
def api_execute_harbor_package(
    payload: HarborExecuteRequest, db: Session = Depends(get_db)
) -> dict[str, Any]:
    try:
        pkg = execute_harbor_package(
            db, task_id=payload.task_id, agent=payload.agent
        )
        return _serialize_harbor_pkg(pkg, payload.task_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/harbor/packages")
def list_harbor_packages(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    pkgs = db.query(HarborPackage).order_by(HarborPackage.created_at.desc()).all()
    return [
        _serialize_harbor_pkg(p, p.task.task_id if p.task else None, p.task.title if p.task else None)
        for p in pkgs
    ]


def _serialize_harbor_pkg(
    p: HarborPackage, task_id: str | None, task_title: str | None = None
) -> dict[str, Any]:
    return {
        "id": p.id,
        "task_id": task_id,
        "task_title": task_title,
        "package_name": p.package_name,
        "package_dir": p.package_dir,
        "harbor_version": p.harbor_version,
        "schema_version": p.schema_version,
        "task_toml": p.task_toml,
        "lint_passed": p.lint_passed,
        "lint_findings": p.lint_findings,
        "docker_available": p.docker_available,
        "execution_status": p.execution_status,
        "execution_output": p.execution_output,
        "reward_value": p.reward_value,
        "files_manifest": p.files_manifest,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }


@router.post("/tasks/{task_id}/validate")
def api_validate_task(task_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        rep = validate_task(db, task_id=task_id)
        return _serialize_validation_report(rep, task_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/quality/reports")
def list_validation_reports(db: Session = Depends(get_db)) -> dict[str, Any]:
    reports = (
        db.query(ValidationReport)
        .order_by(ValidationReport.created_at.desc())
        .all()
    )
    return {
        "methodology": SCORING_METHODOLOGY,
        "reports": [
            _serialize_validation_report(
                r,
                r.task.task_id if r.task else None,
                r.task.title if r.task else None,
            )
            for r in reports
        ],
    }


def _serialize_validation_report(
    r: ValidationReport, task_id: str | None, task_title: str | None = None
) -> dict[str, Any]:
    return {
        "id": r.id,
        "task_id": task_id,
        "task_title": task_title,
        "status": r.status,
        "checks": r.checks,
        "passed_checks": r.passed_checks,
        "total_checks": r.total_checks,
        "overall_quality_score": r.overall_quality_score,
        "quality_dimensions": r.quality_dimensions,
        "scoring_methodology": r.scoring_methodology,
        "summary": r.summary,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


@router.get("/executions")
def list_executions(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    runs = db.query(ExecutionRun).order_by(ExecutionRun.created_at.desc()).limit(200).all()
    return [
        {
            "id": r.id,
            "task_id": r.task_id,
            "stage": r.stage,
            "command": r.command,
            "status": r.status,
            "exit_code": r.exit_code,
            "duration_ms": r.duration_ms,
            "output_log": r.output_log,
            "details": r.details,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in runs
    ]


@router.get("/exports/task/{task_id}")
def export_single_task(task_id: str, db: Session = Depends(get_db)) -> Response:
    task = db.query(GeneratedTask).filter(GeneratedTask.task_id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail=f"Task '{task_id}' not found.")
    bundle = serialize_task_bundle(db, task)
    return JSONResponse(
        content=bundle,
        headers={
            "Content-Disposition": f'attachment; filename="{task_id}.json"'
        },
    )


@router.post("/exports/collection")
def export_collection(
    payload: ExportCollectionRequest, db: Session = Depends(get_db)
) -> Response:
    data = export_collection_json(db, task_ids=payload.task_ids)
    return JSONResponse(
        content=data,
        headers={
            "Content-Disposition": 'attachment; filename="zod-taskforge-collection.json"'
        },
    )


@router.get("/exports/validation/{task_id}")
def export_validation_report(task_id: str, db: Session = Depends(get_db)) -> Response:
    task = db.query(GeneratedTask).filter(GeneratedTask.task_id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail=f"Task '{task_id}' not found.")
    rep = (
        db.query(ValidationReport)
        .filter(ValidationReport.task_db_id == task.id)
        .order_by(ValidationReport.id.desc())
        .first()
    )
    if not rep:
        raise HTTPException(status_code=404, detail="No validation report exists for this task.")
    return JSONResponse(
        content=_serialize_validation_report(rep, task.task_id, task.title),
        headers={
            "Content-Disposition": f'attachment; filename="{task_id}-validation-report.json"'
        },
    )


@router.get("/exports/tests/{task_id}")
def export_test_report(task_id: str, db: Session = Depends(get_db)) -> Response:
    task = db.query(GeneratedTask).filter(GeneratedTask.task_id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail=f"Task '{task_id}' not found.")
    tr = (
        db.query(TestResult)
        .filter(TestResult.task_db_id == task.id)
        .order_by(TestResult.id.desc())
        .first()
    )
    if not tr:
        raise HTTPException(status_code=404, detail="No test execution report exists for this task.")
    return JSONResponse(
        content=_serialize_test_result(tr, task.task_id, task.title),
        headers={
            "Content-Disposition": f'attachment; filename="{task_id}-test-report.json"'
        },
    )


@router.get("/exports/harbor/{task_id}")
def export_harbor_package(task_id: str, db: Session = Depends(get_db)) -> FileResponse:
    try:
        tar_path = export_harbor_tarball(db, task_id=task_id)
        return FileResponse(
            path=str(tar_path),
            filename=tar_path.name,
            media_type="application/gzip",
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/settings")
def get_settings(db: Session = Depends(get_db)) -> dict[str, Any]:
    row = db.query(AppSettings).filter(AppSettings.key == "platform_config").first()
    defaults = {
        "default_repo_url": DEFAULT_REPO_URL,
        "default_branch": "main",
        "pinned_commit_sha": "",
        "gemini_model": os.getenv("TASKFORGE_GEMINI_MODEL", DEFAULT_GEMINI_MODEL),
        "harbor_version": HARBOR_PINNED_VERSION,
        "harbor_verifier_mode": "separate",
        "test_timeout_sec": 180,
    }
    if row and isinstance(row.value, dict):
        defaults.update(row.value)
    defaults["capabilities"] = _capabilities().model_dump()
    return defaults


@router.put("/settings")
def update_settings(
    payload: SettingsUpdateRequest, db: Session = Depends(get_db)
) -> dict[str, Any]:
    row = db.query(AppSettings).filter(AppSettings.key == "platform_config").first()
    current: dict[str, Any] = row.value.copy() if row and isinstance(row.value, dict) else {}
    updates = payload.model_dump(exclude_none=True)
    current.update(updates)
    if row is None:
        row = AppSettings(key="platform_config", value=current)
        db.add(row)
    else:
        row.value = current
    db.commit()
    return get_settings(db)
