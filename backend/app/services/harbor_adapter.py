from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
import time
from pathlib import Path
from typing import Any

from harbor.models.task.config import (
    AgentConfig,
    ArtifactConfig,
    Author,
    EnvironmentConfig,
    NetworkMode,
    PackageInfo,
    TaskConfig,
    VerifierConfig,
    VerifierEnvironmentMode,
)
from sqlalchemy.orm import Session

from app.config import HARBOR_PINNED_VERSION, HARBOR_TASKS_DIR, resolve_harbor_bin
from app.models.db_models import (
    ExecutionRun,
    GeneratedTask,
    HarborPackage,
    ReferenceSolution,
    Repository,
    TestResult,
)


def check_docker_available() -> tuple[bool, str]:
    docker_bin = shutil.which("docker")
    if not docker_bin:
        return False, "Docker CLI is not installed in this environment."
    try:
        proc = subprocess.run(
            [docker_bin, "info"],
            capture_output=True,
            text=True,
            timeout=5,
            shell=False,
        )
        if proc.returncode == 0:
            return True, "Docker daemon is reachable."
        return False, (proc.stderr or proc.stdout or "Docker daemon unreachable.").strip()
    except Exception as exc:
        return False, f"Docker check failed: {exc}"


def get_harbor_cli_version() -> str | None:
    harbor_bin = resolve_harbor_bin()
    if not harbor_bin:
        return None
    try:
        proc = subprocess.run(
            [harbor_bin, "--version"],
            capture_output=True,
            text=True,
            timeout=10,
            shell=False,
        )
        if proc.returncode == 0:
            out = (proc.stdout or proc.stderr).strip()
            return out or HARBOR_PINNED_VERSION
    except Exception:
        pass
    return HARBOR_PINNED_VERSION


def _slugify_package_name(task_id: str) -> str:
    cleaned = re.sub(r"[^a-z0-9._-]+", "-", task_id.lower()).strip(".-")
    return cleaned or "zod-task"


def _build_dockerfile(
    *,
    repo_url: str,
    commit_sha: str,
    copy_tests: bool = False,
) -> str:
    lines = [
        "FROM node:22.14.0-bookworm",
        "",
        "RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates \\",
        "    && rm -rf /var/lib/apt/lists/*",
        "",
        "WORKDIR /workspace",
        f"RUN git clone {repo_url} /workspace \\",
        f"    && git checkout --force {commit_sha} \\",
        "    && npm install -g pnpm@9.15.0 \\",
        "    && pnpm install --ignore-scripts --frozen-lockfile || npm install --ignore-scripts",
        "",
        "RUN chown -R node:node /workspace",
    ]
    if copy_tests:
        lines.extend(
            [
                "COPY tests /tests",
                "RUN chmod +x /tests/test.sh",
            ]
        )
    return "\n".join(lines) + "\n"


def _build_instruction_md(task: GeneratedTask) -> str:
    reqs = "\n".join(f"- {r}" for r in (task.implementation_requirements or []))
    criteria = "\n".join(f"- {c}" for c in (task.acceptance_criteria or []))
    files = "\n".join(f"- `{f}`" for f in (task.relevant_files or []))
    symbols = ", ".join(f"`{s}`" for s in (task.target_symbols or []))
    return (
        f"# {task.title}\n\n"
        f"**Repository:** `{task.repository_name}`\n"
        f"**Baseline Commit:** `{task.baseline_commit_sha}`\n"
        f"**Category:** {task.category}\n"
        f"**Difficulty:** {task.difficulty}\n\n"
        f"## Problem Description\n\n{task.problem_description}\n\n"
        f"## Target Files & Symbols\n\n{files}\n\n"
        f"Relevant exported symbols: {symbols}\n\n"
        f"## Implementation Requirements\n\n{reqs}\n\n"
        f"## Expected Behavior\n\n{task.expected_behavior}\n\n"
        f"## Acceptance Criteria\n\n{criteria}\n"
    )


def _build_solve_sh(solution: ReferenceSolution | None) -> str:
    if solution and solution.patch_diff.strip():
        return (
            "#!/bin/bash\n"
            "set -euo pipefail\n\n"
            "cd /workspace\n"
            'SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"\n'
            'git apply --whitespace=nowarn "$SCRIPT_DIR/solution.patch"\n'
        )
    return (
        "#!/bin/bash\n"
        "set -euo pipefail\n"
        "echo 'Reference solution patch has not been generated yet.' >&2\n"
        "exit 1\n"
    )


def _build_test_sh(
    *,
    test_rel_path: str,
    existing_tests: list[str],
    separate_mode: bool,
) -> str:
    existing_cmd = ""
    if existing_tests:
        joined = " ".join(f'"{t}"' for t in existing_tests)
        existing_cmd = f"./node_modules/.bin/vitest run --reporter=verbose {joined}\n"

    workspace_restore = (
        "if [ -d /artifacts/workspace ]; then\n"
        "  rm -rf /workspace && cp -a /artifacts/workspace /workspace\n"
        "fi\n"
        if separate_mode
        else ""
    )

    return (
        "#!/bin/bash\n"
        "set -uo pipefail\n\n"
        "mkdir -p /logs/verifier\n"
        f"{workspace_restore}"
        "cd /workspace\n\n"
        f'mkdir -p "$(dirname "{test_rel_path}")"\n'
        f'cp /tests/generated.test.ts "{test_rel_path}"\n\n'
        "set +e\n"
        f'./node_modules/.bin/vitest run --reporter=verbose "{test_rel_path}"\n'
        "TEST_EXIT=$?\n"
        "REG_EXIT=0\n"
        + (
            f"if [ $TEST_EXIT -eq 0 ]; then\n  {existing_cmd}  REG_EXIT=$?\nfi\n"
            if existing_cmd
            else ""
        )
        + "set -e\n\n"
        "if [ $TEST_EXIT -eq 0 ] && [ $REG_EXIT -eq 0 ]; then\n"
        "  echo 1 > /logs/verifier/reward.txt\n"
        "  exit 0\n"
        "else\n"
        "  echo 0 > /logs/verifier/reward.txt\n"
        "  exit 1\n"
        "fi\n"
    )


def _build_task_readme(task: GeneratedTask, pkg_dir_name: str) -> str:
    return (
        f"# Harbor v{HARBOR_PINNED_VERSION} Task: {task.title}\n\n"
        f"- **Task ID:** `{task.task_id}`\n"
        f"- **Repository:** `{task.repository_name}` (`{task.baseline_commit_sha}`)\n"
        f"- **Category:** {task.category} ({task.difficulty})\n\n"
        "## Verification Commands\n\n"
        "```bash\n"
        f"# Lint against Harbor v{HARBOR_PINNED_VERSION} rules\n"
        f"harbor lint harbor_tasks/{pkg_dir_name} --json\n\n"
        "# Run oracle reference solution in Docker\n"
        f"harbor run -p harbor_tasks/{pkg_dir_name} -a oracle\n"
        "```\n"
    )


def run_harbor_lint(package_dir: Path) -> tuple[bool, list[dict[str, Any]], str]:
    harbor_bin = resolve_harbor_bin()
    if not harbor_bin:
        return False, [{"rule": "cli-missing", "message": "Harbor CLI not found."}], ""

    proc = subprocess.run(
        [harbor_bin, "lint", str(package_dir), "--json"],
        capture_output=True,
        text=True,
        timeout=60,
        shell=False,
    )
    raw = (proc.stdout or "").strip()
    findings: list[dict[str, Any]] = []
    if raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                findings = parsed
        except json.JSONDecodeError:
            findings = [{"rule": "parse-error", "message": raw}]
    lint_passed = proc.returncode == 0 and len(findings) == 0
    return lint_passed, findings, (proc.stdout + "\n" + proc.stderr).strip()


def generate_harbor_package(
    db: Session,
    *,
    task_id: str,
    verifier_mode: str = "separate",
    author_name: str = "ZOD TASKFORGE AI",
    author_email: str = "taskforge@example.com",
) -> HarborPackage:
    task = db.query(GeneratedTask).filter(GeneratedTask.task_id == task_id).first()
    if not task:
        raise ValueError(f"Task '{task_id}' not found.")
    repo = db.query(Repository).filter(Repository.id == task.repository_id).first()
    if not repo:
        raise ValueError("Parent repository not found.")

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

    started = time.monotonic()
    pkg_slug = _slugify_package_name(task.task_id)
    package_dir = (HARBOR_TASKS_DIR / pkg_slug).resolve()
    if not str(package_dir).startswith(str(HARBOR_TASKS_DIR.resolve()) + os.sep):
        raise ValueError("Unsafe Harbor package path.")

    if package_dir.exists():
        shutil.rmtree(package_dir)

    env_dir = package_dir / "environment"
    sol_dir = package_dir / "solution"
    tests_dir = package_dir / "tests"
    env_dir.mkdir(parents=True, exist_ok=True)
    sol_dir.mkdir(parents=True, exist_ok=True)
    tests_dir.mkdir(parents=True, exist_ok=True)

    separate = verifier_mode == "separate"
    cfg = TaskConfig(
        schema_version="1.4",
        task=PackageInfo(
            name=f"zod-taskforge/{pkg_slug}",
            version="0.1.0",
            description=task.title,
            authors=[Author(name=author_name, email=author_email)],
            keywords=["zod", "typescript", task.category.lower().replace(" ", "-")],
        ),
        metadata={
            "task_id": task.task_id,
            "repository_url": repo.repo_url,
            "baseline_commit_sha": task.baseline_commit_sha,
            "category": task.category,
            "difficulty": task.difficulty,
            "harbor_version": HARBOR_PINNED_VERSION,
        },
        verifier=VerifierConfig(
            timeout_sec=600.0,
            environment_mode=(
                VerifierEnvironmentMode.SEPARATE
                if separate
                else VerifierEnvironmentMode.SHARED
            ),
        ),
        agent=AgentConfig(
            timeout_sec=900.0,
            user="node",
        ),
        environment=EnvironmentConfig(
            build_timeout_sec=600.0,
            cpus=2,
            memory_mb=4096,
            storage_mb=10240,
            network_mode=NetworkMode.PUBLIC,
            workdir="/workspace",
        ),
        artifacts=[
            ArtifactConfig(source="/workspace", destination="workspace")
        ]
        if separate
        else [],
    )
    task_toml_str = cfg.model_dump_toml()

    (package_dir / "task.toml").write_text(task_toml_str, encoding="utf-8")
    (package_dir / "instruction.md").write_text(
        _build_instruction_md(task), encoding="utf-8"
    )
    (package_dir / "README.md").write_text(
        _build_task_readme(task, pkg_slug), encoding="utf-8"
    )
    (env_dir / "Dockerfile").write_text(
        _build_dockerfile(
            repo_url=repo.repo_url,
            commit_sha=task.baseline_commit_sha,
            copy_tests=False,
        ),
        encoding="utf-8",
    )

    solve_sh_path = sol_dir / "solve.sh"
    solve_sh_path.write_text(_build_solve_sh(sol), encoding="utf-8")
    os.chmod(
        solve_sh_path,
        os.stat(solve_sh_path).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH,
    )
    if sol and sol.patch_diff.strip():
        (sol_dir / "solution.patch").write_text(sol.patch_diff, encoding="utf-8")

    test_rel_path = (
        test_res.test_file_path
        if test_res
        else f"packages/zod/src/{task.task_id}.test.ts"
    )
    existing_tests = test_res.existing_test_files if test_res else []
    test_code = (
        test_res.test_code
        if test_res
        else 'import { describe, expect, test } from "vitest";\n\ndescribe("pending", () => {\n  test("requires test generation", () => {\n    expect(false).toBe(true);\n  });\n});\n'
    )
    (tests_dir / "generated.test.ts").write_text(test_code, encoding="utf-8")

    test_sh_path = tests_dir / "test.sh"
    test_sh_path.write_text(
        _build_test_sh(
            test_rel_path=test_rel_path,
            existing_tests=existing_tests,
            separate_mode=separate,
        ),
        encoding="utf-8",
    )
    os.chmod(
        test_sh_path,
        os.stat(test_sh_path).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH,
    )

    if separate:
        (tests_dir / "Dockerfile").write_text(
            _build_dockerfile(
                repo_url=repo.repo_url,
                commit_sha=task.baseline_commit_sha,
                copy_tests=True,
            ),
            encoding="utf-8",
        )

    lint_passed, lint_findings, lint_raw = run_harbor_lint(package_dir)
    docker_ok, docker_msg = check_docker_available()

    manifest = sorted(
        p.relative_to(package_dir).as_posix()
        for p in package_dir.rglob("*")
        if p.is_file()
    )

    pkg = HarborPackage(
        task_db_id=task.id,
        package_name=f"zod-taskforge/{pkg_slug}",
        package_dir=str(package_dir),
        harbor_version=get_harbor_cli_version() or HARBOR_PINNED_VERSION,
        schema_version="1.4",
        task_toml=task_toml_str,
        lint_passed=lint_passed,
        lint_findings=lint_findings,
        docker_available=docker_ok,
        execution_status="PACKAGED_LINT_PASSED" if lint_passed else "PACKAGED_LINT_WARNINGS",
        execution_output=f"Harbor lint passed={lint_passed} ({len(lint_findings)} findings). Docker: {docker_msg}\n{lint_raw}",
        reward_value=None,
        files_manifest=manifest,
    )
    db.add(pkg)
    db.commit()
    db.refresh(pkg)

    elapsed_ms = int((time.monotonic() - started) * 1000)
    db.add(
        ExecutionRun(
            task_id=task.task_id,
            stage="harbor_packaging",
            command=f"harbor lint {package_dir} --json",
            status="SUCCESS" if lint_passed else "NEEDS_REVIEW",
            exit_code=0 if lint_passed else 1,
            duration_ms=elapsed_ms,
            output_log=pkg.execution_output,
            details={"package_id": pkg.id, "manifest": manifest},
        )
    )
    db.commit()
    return pkg


def execute_harbor_package(
    db: Session, *, task_id: str, agent: str = "oracle"
) -> HarborPackage:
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
        pkg = generate_harbor_package(db, task_id=task_id)

    package_dir = Path(pkg.package_dir)
    docker_ok, docker_msg = check_docker_available()
    harbor_bin = resolve_harbor_bin()

    if not harbor_bin:
        pkg.docker_available = docker_ok
        pkg.execution_status = "HARBOR_CLI_UNAVAILABLE"
        pkg.execution_output = "Harbor CLI binary not found."
        db.commit()
        return pkg

    if not docker_ok:
        pkg.docker_available = False
        pkg.execution_status = "UNVERIFIED_NO_DOCKER"
        pkg.execution_output = (
            f"Docker daemon is unavailable in this environment ({docker_msg}). "
            f"Harbor v{HARBOR_PINNED_VERSION} package structure and `harbor lint` are verified, "
            f"and live container execution remains unverified until run on a Docker-enabled host:\n"
            f"  harbor run -p {package_dir} -a {agent}"
        )
        db.commit()

        db.add(
            ExecutionRun(
                task_id=task.task_id,
                stage="harbor_execution",
                command=f"harbor run -p {package_dir} -a {agent}",
                status="UNVERIFIED_NO_DOCKER",
                exit_code=None,
                duration_ms=0,
                output_log=pkg.execution_output,
                details={"docker_available": False},
            )
        )
        db.commit()
        return pkg

    started = time.monotonic()
    cmd = [harbor_bin, "run", "-p", str(package_dir), "-a", agent]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=600,
        shell=False,
    )
    elapsed_ms = int((time.monotonic() - started) * 1000)
    out = (proc.stdout + "\n" + proc.stderr).strip()

    pkg.docker_available = True
    pkg.execution_status = "EXECUTED_PASSED" if proc.returncode == 0 else "EXECUTED_FAILED"
    pkg.execution_output = out[:25000]
    pkg.reward_value = 1.0 if proc.returncode == 0 else 0.0
    db.commit()

    db.add(
        ExecutionRun(
            task_id=task.task_id,
            stage="harbor_execution",
            command=" ".join(cmd),
            status="SUCCESS" if proc.returncode == 0 else "FAILED",
            exit_code=proc.returncode,
            duration_ms=elapsed_ms,
            output_log=out[:20000],
            details={"reward": pkg.reward_value, "agent": agent},
        )
    )
    db.commit()
    return pkg
