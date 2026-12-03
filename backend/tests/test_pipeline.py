from __future__ import annotations

import json
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import Base, build_engine, get_db  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models.db_models import (  # noqa: E402
    GeneratedTask,
    Repository,
    RepositorySnapshot,
)
from app.services.harbor_adapter import generate_harbor_package  # noqa: E402
from app.services.reference_solution import ensure_worktree  # noqa: E402
from app.services.repository_analyzer import (  # noqa: E402
    analyze_repository,
    clone_or_update_repository,
    verify_commit,
)
from app.services.task_generator import _verify_task_grounding  # noqa: E402
from app.services.validation_engine import validate_task  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402


def _create_sample_ts_git_repo(repo_path: Path) -> str:
    repo_path.mkdir(parents=True, exist_ok=True)
    (repo_path / "src").mkdir(parents=True, exist_ok=True)
    (repo_path / "package.json").write_text(
        json.dumps(
            {
                "name": "sample-zod-repo",
                "version": "1.0.0",
                "type": "module",
                "scripts": {"test": "vitest run"},
            }
        ),
        encoding="utf-8",
    )
    (repo_path / "src" / "stringSchema.ts").write_text(
        "export interface StringOptions {\n"
        "  trim?: boolean;\n"
        "}\n\n"
        "export function parseString(value: unknown, opts: StringOptions = {}): string {\n"
        "  if (typeof value !== 'string') {\n"
        "    throw new Error('Expected string');\n"
        "  }\n"
        "  return opts.trim ? value.trim() : value;\n"
        "}\n",
        encoding="utf-8",
    )
    (repo_path / "src" / "stringSchema.test.ts").write_text(
        "import assert from 'node:assert/strict';\n"
        "import { parseString } from './stringSchema.ts';\n"
        "assert.equal(parseString('hi'), 'hi');\n",
        encoding="utf-8",
    )

    subprocess.run(["git", "init", "-b", "main"], cwd=repo_path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo_path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo_path, check=True)
    subprocess.run(["git", "add", "."], cwd=repo_path, check=True)
    subprocess.run(["git", "commit", "-m", "Initial commit"], cwd=repo_path, check=True, capture_output=True)
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo_path, text=True).strip()
    return sha


@pytest.fixture()
def db_session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import app.services.export_service as exp_svc
    import app.services.harbor_adapter as harbor_svc
    import app.services.reference_solution as sol_svc
    import app.services.repository_analyzer as repo_svc

    repos_dir = tmp_path / "repos"
    worktrees_dir = tmp_path / "worktrees"
    harbor_dir = tmp_path / "harbor_tasks"
    exports_dir = tmp_path / "exports"
    for d in (repos_dir, worktrees_dir, harbor_dir, exports_dir):
        d.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(repo_svc, "REPOS_DIR", repos_dir)
    monkeypatch.setattr(sol_svc, "WORKTREES_DIR", worktrees_dir)
    monkeypatch.setattr(harbor_svc, "HARBOR_TASKS_DIR", harbor_dir)
    monkeypatch.setattr(exp_svc, "EXPORTS_DIR", exports_dir)

    db_file = tmp_path / "test_taskforge.db"
    engine = build_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session = TestingSession()
    try:
        yield session, engine, TestingSession
    finally:
        session.close()
        engine.dispose()


def test_empty_database_starts_with_zero_records(db_session):
    _, _, TestingSession = db_session
    app = create_app()

    def override_db():
        s = TestingSession()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as client:
        res = client.get("/api/dashboard/overview")
        assert res.status_code == 200
        body = res.json()
        assert body["counts"]["repositories"] == 0
        assert body["counts"]["tasks"] == 0
        assert body["counts"]["average_quality_score"] is None


def test_full_local_repo_analysis_grounding_harbor_validation_and_export(db_session, tmp_path: Path):
    session, _, TestingSession = db_session
    origin_repo = tmp_path / "origin_zod"
    expected_sha = _create_sample_ts_git_repo(origin_repo)

    # 1. Clone and verify commit
    repo = clone_or_update_repository(
        session,
        repo_url=str(origin_repo),
        branch="main",
        baseline_commit_sha=expected_sha,
        install_dependencies=False,
        allow_local=True,
    )
    assert repo.baseline_commit_sha == expected_sha
    assert repo.baseline_verified is True

    valid_res = verify_commit(session, repository_id=repo.id, commit_sha=expected_sha[:8])
    assert valid_res["valid"] is True
    assert valid_res["commit_sha"] == expected_sha

    invalid_res = verify_commit(session, repository_id=repo.id, commit_sha="0000000")
    assert invalid_res["valid"] is False

    # 2. Analyze AST
    snapshot = analyze_repository(session, repository_id=repo.id)
    assert snapshot.commit_sha == expected_sha
    assert snapshot.ts_file_count == 2
    assert snapshot.test_file_count == 1
    symbol_names = {s["name"] for s in snapshot.exported_symbols}
    assert "parseString" in symbol_names
    assert "StringOptions" in symbol_names

    # 3. Grounding verification rejects nonexistent files/symbols & passes valid ones
    ok_valid, v_files, v_syms, _ = _verify_task_grounding(
        task_payload={
            "relevant_files": ["src/stringSchema.ts"],
            "target_symbols": ["parseString", "StringOptions"],
        },
        snapshot=snapshot,
        repo_dir=Path(repo.local_path),
    )
    assert ok_valid is True
    assert v_files == ["src/stringSchema.ts"]
    assert set(v_syms) == {"parseString", "StringOptions"}

    ok_fake, f_files, _, notes = _verify_task_grounding(
        task_payload={
            "relevant_files": ["src/doesNotExist.ts"],
            "target_symbols": ["nonExistentFn"],
        },
        snapshot=snapshot,
        repo_dir=Path(repo.local_path),
    )
    assert ok_fake is False
    assert f_files == []
    assert "src/doesNotExist.ts" in notes["missing_files"]

    # 4. Create task record & isolated worktree reference solution
    task = GeneratedTask(
        task_id="zod-test-trim-empty-001",
        repository_id=repo.id,
        snapshot_id=snapshot.id,
        repository_name=repo.name,
        baseline_commit_sha=expected_sha,
        title="Reject whitespace-only input in parseString when trim is enabled",
        category="Validation Logic",
        difficulty="easy",
        problem_description=(
            "Update parseString in src/stringSchema.ts so that when opts.trim is true and the "
            "trimmed result is empty, it throws a descriptive ValidationError instead of returning ''."
        ),
        relevant_files=["src/stringSchema.ts"],
        target_symbols=["parseString", "StringOptions"],
        implementation_requirements=["Throw an Error when trimmed string length is 0"],
        acceptance_criteria=[
            "parseString('   ', { trim: true }) throws an error",
            "parseString('  ok  ', { trim: true }) returns 'ok'",
        ],
        expected_behavior="Trimmed empty strings fail validation cleanly.",
        test_requirements=["Verify whitespace-only rejection and normal trimming."],
        grounding_verified=True,
        grounding_notes={"verified_files": ["src/stringSchema.ts"], "verified_symbols": ["parseString"]},
        generation_model="test-harness",
    )
    session.add(task)
    session.commit()
    session.refresh(task)

    wt_dir = tmp_path / "wt_sol"
    ensure_worktree(
        repo_dir=Path(repo.local_path),
        worktree_dir=wt_dir,
        commit_sha=expected_sha,
        branch_name="taskforge/test-sol",
    )
    assert (wt_dir / "src" / "stringSchema.ts").is_file()

    # 5. Generate Harbor v0.25.0 package and run real `harbor lint --json`
    pkg = generate_harbor_package(session, task_id=task.task_id, verifier_mode="separate")
    assert pkg.schema_version == "1.4"
    assert pkg.lint_passed is True, f"Harbor lint findings: {pkg.lint_findings}"
    assert "task.toml" in pkg.files_manifest
    assert "instruction.md" in pkg.files_manifest
    assert "environment/Dockerfile" in pkg.files_manifest
    assert "solution/solve.sh" in pkg.files_manifest
    assert "tests/test.sh" in pkg.files_manifest

    # 6. Run validation engine (without tests yet -> must NOT be marked PASSED!)
    report = validate_task(session, task_id=task.task_id)
    assert report.status != "PASSED"
    assert 0.0 <= report.overall_quality_score <= 100.0
    assert report.total_checks == 12

    # 7. Verify API persistence & exports
    app = create_app()

    def override_db():
        s = TestingSession()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as client:
        tasks_res = client.get("/api/tasks")
        assert tasks_res.status_code == 200
        assert len(tasks_res.json()) == 1

        exp_task = client.get(f"/api/exports/task/{task.task_id}")
        assert exp_task.status_code == 200
        assert exp_task.json()["task"]["task_id"] == task.task_id

        exp_val = client.get(f"/api/exports/validation/{task.task_id}")
        assert exp_val.status_code == 200
        assert exp_val.json()["status"] == report.status

        exp_tar = client.get(f"/api/exports/harbor/{task.task_id}")
        assert exp_tar.status_code == 200
        tar_tmp = tmp_path / "pkg.tar.gz"
        tar_tmp.write_bytes(exp_tar.content)
        with tarfile.open(tar_tmp, "r:gz") as tf:
            names = tf.getnames()
            assert any(n.endswith("/task.toml") for n in names)

        exp_col = client.post("/api/exports/collection", json={"include_solutions": True})
        assert exp_col.status_code == 200
        assert exp_col.json()["task_count"] == 1

        settings_put = client.put(
            "/api/settings",
            json={"harbor_verifier_mode": "shared", "test_timeout_sec": 240},
        )
        assert settings_put.status_code == 200
        assert settings_put.json()["harbor_verifier_mode"] == "shared"
        assert settings_put.json()["test_timeout_sec"] == 240


def test_validation_engine_rewards_discriminating_tests_and_clean_patch(db_session, tmp_path: Path):
    from app.models.db_models import ReferenceSolution, TestResult

    session, _, _ = db_session
    origin_repo = tmp_path / "origin_val"
    sha = _create_sample_ts_git_repo(origin_repo)
    repo = clone_or_update_repository(
        session,
        repo_url=str(origin_repo),
        branch="main",
        baseline_commit_sha=sha,
        install_dependencies=False,
        allow_local=True,
    )
    snapshot = analyze_repository(session, repository_id=repo.id)

    task = GeneratedTask(
        task_id="zod-val-check-002",
        repository_id=repo.id,
        snapshot_id=snapshot.id,
        repository_name=repo.name,
        baseline_commit_sha=sha,
        title="Validate non-empty string after trim",
        category="Validation Logic",
        difficulty="medium",
        problem_description=(
            "Ensure parseString rejects empty strings after trimming when opts.trim is true "
            "while preserving normal trimming behavior for non-empty inputs."
        ),
        relevant_files=["src/stringSchema.ts"],
        target_symbols=["parseString"],
        implementation_requirements=["Throw on empty trimmed output"],
        acceptance_criteria=["Throws on whitespace-only string", "Trims valid string"],
        expected_behavior="Empty trimmed values raise an error.",
        test_requirements=["Unit test whitespace-only input"],
        grounding_verified=True,
        grounding_notes={"verified_files": ["src/stringSchema.ts"], "verified_symbols": ["parseString"]},
        generation_model="test-harness",
    )
    session.add(task)
    session.commit()
    session.refresh(task)

    # Create isolated worktree edit and capture real git diff
    wt = tmp_path / "wt_val"
    ensure_worktree(repo_dir=Path(repo.local_path), worktree_dir=wt, commit_sha=sha, branch_name="taskforge/val-002")
    target_file = wt / "src" / "stringSchema.ts"
    target_file.write_text(
        target_file.read_text(encoding="utf-8").replace(
            "return opts.trim ? value.trim() : value;",
            "const out = opts.trim ? value.trim() : value;\n  if (opts.trim && out.length === 0) throw new Error('Empty');\n  return out;",
        ),
        encoding="utf-8",
    )
    patch = subprocess.check_output(["git", "diff", "--no-color"], cwd=wt, text=True)
    assert "out.length === 0" in patch

    sol = ReferenceSolution(
        task_db_id=task.id,
        worktree_path=str(wt),
        branch_name="taskforge/val-002",
        baseline_commit_sha=sha,
        solution_commit_sha=sha,
        patch_sha256="a" * 64,
        patch_diff=patch,
        modified_files=["src/stringSchema.ts"],
        summary="Reject empty trimmed strings.",
        applies_cleanly=True,
        tests_passed=True,
    )
    tr = TestResult(
        task_db_id=task.id,
        test_file_path="src/stringSchema.test.ts",
        test_code="test('ok', () => {})",
        existing_test_files=["src/stringSchema.test.ts"],
        baseline_exit_code=1,
        baseline_passed=False,
        reference_exit_code=0,
        reference_passed=True,
        regression_exit_code=0,
        regression_passed=True,
        baseline_failed_as_expected=True,
        duration_ms=42,
    )
    session.add_all([sol, tr])
    session.commit()

    generate_harbor_package(session, task_id=task.task_id, verifier_mode="separate")
    report = validate_task(session, task_id=task.task_id)
    assert report.status == "PASSED"
    assert report.overall_quality_score >= 85.0
    assert report.quality_dimensions["test_coverage"] == 100.0

