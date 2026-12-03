from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from app.config import PROJECT_ROOT, REPOS_DIR, SCRIPTS_DIR
from app.models.db_models import ExecutionRun, Repository, RepositorySnapshot

ALLOWED_GIT_HOSTS = {"github.com", "www.github.com"}


def validate_repo_url(repo_url: str, *, allow_local: bool = False) -> str:
    cleaned = repo_url.strip()
    if not cleaned:
        raise ValueError("Repository URL cannot be empty.")

    if allow_local and (cleaned.startswith("/") or cleaned.startswith("file://")):
        return cleaned

    parsed = urlparse(cleaned)
    if parsed.scheme != "https" or parsed.netloc.lower() not in ALLOWED_GIT_HOSTS:
        raise ValueError(
            "Repository URL must use https://github.com/<owner>/<repo>."
        )
    if not re.match(r"^/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?/?$", parsed.path):
        raise ValueError("Invalid GitHub repository path format.")
    return cleaned.rstrip("/")


def _repo_slug(repo_url: str) -> str:
    parsed = urlparse(repo_url)
    parts = [p for p in parsed.path.split("/") if p]
    if parts:
        name = parts[-1].removesuffix(".git")
        safe = re.sub(r"[^A-Za-z0-9_.-]", "_", name)
        return safe or "repo"
    return "repo"


def _run_cmd(
    cmd: list[str], cwd: Path | None = None, timeout: int = 300
) -> tuple[int, str, str, int]:
    started = time.monotonic()
    proc = subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        timeout=timeout,
        shell=False,
    )
    elapsed_ms = int((time.monotonic() - started) * 1000)
    return proc.returncode, proc.stdout, proc.stderr, elapsed_ms


def _record_run(
    db: Session,
    *,
    stage: str,
    command: list[str],
    exit_code: int | None,
    duration_ms: int,
    output: str,
    status: str,
    task_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    run = ExecutionRun(
        task_id=task_id,
        stage=stage,
        command=" ".join(command),
        status=status,
        exit_code=exit_code,
        duration_ms=duration_ms,
        output_log=output[:20000],
        details=details or {},
    )
    db.add(run)
    db.commit()


def clone_or_update_repository(
    db: Session,
    *,
    repo_url: str,
    branch: str = "main",
    baseline_commit_sha: str | None = None,
    install_dependencies: bool = True,
    allow_local: bool = False,
) -> Repository:
    validated_url = validate_repo_url(repo_url, allow_local=allow_local)
    slug = _repo_slug(validated_url)
    local_dir = (REPOS_DIR / slug).resolve()
    if not str(local_dir).startswith(str(REPOS_DIR.resolve()) + os.sep):
        raise ValueError("Resolved repository path escapes workspace directory.")

    logs: list[str] = []
    total_ms = 0

    if (local_dir / ".git").exists():
        cmd = ["git", "fetch", "--all", "--tags", "--prune"]
        rc, out, err, ms = _run_cmd(cmd, cwd=local_dir, timeout=180)
        total_ms += ms
        logs.append(f"$ {' '.join(cmd)}\n{out}{err}")
        if rc != 0:
            _record_run(
                db,
                stage="repository_clone",
                command=cmd,
                exit_code=rc,
                duration_ms=total_ms,
                output="\n".join(logs),
                status="FAILED",
            )
            raise RuntimeError(f"git fetch failed: {err or out}")
    else:
        if local_dir.exists():
            shutil.rmtree(local_dir)
        cmd = ["git", "clone", "--branch", branch, validated_url, str(local_dir)]
        rc, out, err, ms = _run_cmd(cmd, cwd=REPOS_DIR, timeout=300)
        total_ms += ms
        logs.append(f"$ {' '.join(cmd)}\n{out}{err}")
        if rc != 0:
            _record_run(
                db,
                stage="repository_clone",
                command=cmd,
                exit_code=rc,
                duration_ms=total_ms,
                output="\n".join(logs),
                status="FAILED",
            )
            raise RuntimeError(f"git clone failed: {err or out}")

    target_ref = baseline_commit_sha.strip() if baseline_commit_sha else f"origin/{branch}"
    if baseline_commit_sha:
        rc, out, err, ms = _run_cmd(
            ["git", "cat-file", "-e", f"{target_ref}^{{commit}}"], cwd=local_dir
        )
        total_ms += ms
        if rc != 0:
            raise ValueError(
                f"Baseline commit '{target_ref}' was not found in repository."
            )
        checkout_cmd = ["git", "checkout", "--force", target_ref]
    else:
        checkout_cmd = ["git", "checkout", "--force", branch]

    rc, out, err, ms = _run_cmd(checkout_cmd, cwd=local_dir)
    total_ms += ms
    logs.append(f"$ {' '.join(checkout_cmd)}\n{out}{err}")
    if rc != 0:
        raise RuntimeError(f"git checkout failed: {err or out}")

    if not baseline_commit_sha:
        _run_cmd(["git", "reset", "--hard", f"origin/{branch}"], cwd=local_dir)

    rc, head_out, head_err, ms = _run_cmd(["git", "rev-parse", "HEAD"], cwd=local_dir)
    total_ms += ms
    if rc != 0:
        raise RuntimeError(f"Failed to resolve HEAD commit: {head_err}")
    resolved_sha = head_out.strip()

    if install_dependencies and (local_dir / "package.json").exists():
        pkg_mgr = shutil.which("bun") or shutil.which("npm")
        if pkg_mgr:
            install_cmd = (
                [pkg_mgr, "install", "--ignore-scripts"]
                if os.path.basename(pkg_mgr) == "bun"
                else [pkg_mgr, "install", "--ignore-scripts", "--no-audit", "--no-fund"]
            )
            rc_dep, out_dep, err_dep, ms_dep = _run_cmd(
                install_cmd, cwd=local_dir, timeout=300
            )
            total_ms += ms_dep
            logs.append(f"$ {' '.join(install_cmd)} (exit={rc_dep})\n{out_dep}{err_dep}")

    repo = db.query(Repository).filter(Repository.repo_url == validated_url).first()
    if repo is None:
        repo = Repository(
            name=slug,
            repo_url=validated_url,
            local_path=str(local_dir),
            default_branch=branch,
            baseline_commit_sha=resolved_sha,
            baseline_verified=True,
            last_cloned_at=datetime.now(timezone.utc),
        )
        db.add(repo)
    else:
        repo.local_path = str(local_dir)
        repo.default_branch = branch
        repo.baseline_commit_sha = resolved_sha
        repo.baseline_verified = True
        repo.last_cloned_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(repo)

    _record_run(
        db,
        stage="repository_clone",
        command=["git", "clone/checkout", validated_url, resolved_sha],
        exit_code=0,
        duration_ms=total_ms,
        output="\n".join(logs),
        status="SUCCESS",
        details={"repository_id": repo.id, "commit_sha": resolved_sha},
    )
    return repo


def verify_commit(db: Session, *, repository_id: int, commit_sha: str) -> dict[str, Any]:
    repo = db.query(Repository).filter(Repository.id == repository_id).first()
    if not repo:
        raise ValueError(f"Repository {repository_id} not found.")
    local_dir = Path(repo.local_path)
    if not (local_dir / ".git").exists():
        raise ValueError("Local repository clone does not exist on disk.")

    cleaned_sha = commit_sha.strip()
    if not re.match(r"^[0-9a-fA-F]{7,64}$", cleaned_sha):
        raise ValueError("Commit SHA must be a 7-64 character hexadecimal Git hash.")

    rc, full_sha, err, ms = _run_cmd(
        ["git", "rev-parse", "--verify", f"{cleaned_sha}^{{commit}}"], cwd=local_dir
    )
    if rc != 0:
        _record_run(
            db,
            stage="commit_verification",
            command=["git", "rev-parse", "--verify", cleaned_sha],
            exit_code=rc,
            duration_ms=ms,
            output=err,
            status="FAILED",
        )
        return {
            "valid": False,
            "commit_sha": cleaned_sha,
            "error": err.strip() or "Commit SHA not found in cloned repository.",
        }

    resolved_sha = full_sha.strip()
    rc2, log_out, _, ms2 = _run_cmd(
        ["git", "log", "-1", "--format=%H%n%an%n%aI%n%s", resolved_sha], cwd=local_dir
    )
    lines = log_out.splitlines() if rc2 == 0 else []
    author = lines[1] if len(lines) > 1 else ""
    date = lines[2] if len(lines) > 2 else ""
    message = lines[3] if len(lines) > 3 else ""

    # Check out verified baseline commit cleanly
    rc_co, _, co_err, ms3 = _run_cmd(
        ["git", "checkout", "--force", resolved_sha], cwd=local_dir
    )
    if rc_co != 0:
        raise RuntimeError(f"Failed to check out commit {resolved_sha}: {co_err}")

    repo.baseline_commit_sha = resolved_sha
    repo.baseline_verified = True
    db.commit()

    _record_run(
        db,
        stage="commit_verification",
        command=["git", "rev-parse", "--verify", resolved_sha],
        exit_code=0,
        duration_ms=ms + ms2 + ms3,
        output=f"Verified and checked out {resolved_sha}\n{message}",
        status="SUCCESS",
        details={"repository_id": repo.id, "commit_sha": resolved_sha},
    )

    return {
        "valid": True,
        "commit_sha": resolved_sha,
        "author": author,
        "date": date,
        "message": message,
    }


def _collect_directory_tree(repo_dir: Path, limit: int = 500) -> tuple[list[str], int]:
    tree: list[str] = []
    total = 0
    ignore_dirs = {".git", "node_modules", "dist", "build", ".turbo", "coverage"}
    for root, dirs, files in os.walk(repo_dir):
        dirs[:] = sorted(d for d in dirs if d not in ignore_dirs)
        for filename in sorted(files):
            total += 1
            if len(tree) < limit:
                rel = Path(root, filename).relative_to(repo_dir).as_posix()
                tree.append(rel)
    return tree, total


def _extract_package_info(repo_dir: Path) -> dict[str, Any]:
    root_pkg_path = repo_dir / "package.json"
    info: dict[str, Any] = {"root": {}, "workspaces": []}
    if root_pkg_path.exists():
        try:
            root_pkg = json.loads(root_pkg_path.read_text(encoding="utf-8"))
            info["root"] = {
                "name": root_pkg.get("name"),
                "version": root_pkg.get("version"),
                "type": root_pkg.get("type"),
                "workspaces": root_pkg.get("workspaces", []),
                "scripts": root_pkg.get("scripts", {}),
                "dependencies": root_pkg.get("dependencies", {}),
                "devDependencies": root_pkg.get("devDependencies", {}),
            }
        except json.JSONDecodeError:
            pass

    packages_dir = repo_dir / "packages"
    if packages_dir.is_dir():
        for child in sorted(packages_dir.iterdir()):
            pkg_file = child / "package.json"
            if pkg_file.is_file():
                try:
                    p = json.loads(pkg_file.read_text(encoding="utf-8"))
                    info["workspaces"].append(
                        {
                            "dir": f"packages/{child.name}",
                            "name": p.get("name"),
                            "version": p.get("version"),
                            "description": p.get("description", ""),
                            "dependencies": p.get("dependencies", {}),
                            "devDependencies": p.get("devDependencies", {}),
                        }
                    )
                except json.JSONDecodeError:
                    continue
    return info


def analyze_repository(
    db: Session, *, repository_id: int, commit_sha: str | None = None
) -> RepositorySnapshot:
    repo = db.query(Repository).filter(Repository.id == repository_id).first()
    if not repo:
        raise ValueError(f"Repository {repository_id} not found.")
    local_dir = Path(repo.local_path)
    if not (local_dir / ".git").exists():
        raise ValueError("Repository clone directory does not exist.")

    if commit_sha:
        verify_res = verify_commit(db, repository_id=repository_id, commit_sha=commit_sha)
        if not verify_res["valid"]:
            raise ValueError(verify_res.get("error", "Invalid commit SHA"))

    rc, sha_out, sha_err, _ = _run_cmd(["git", "rev-parse", "HEAD"], cwd=local_dir)
    if rc != 0:
        raise RuntimeError(f"Failed to read HEAD SHA: {sha_err}")
    active_sha = sha_out.strip()

    rc_log, log_out, _, _ = _run_cmd(
        ["git", "log", "-1", "--format=%an%n%aI%n%s", active_sha], cwd=local_dir
    )
    log_lines = log_out.splitlines() if rc_log == 0 else []
    commit_author = log_lines[0] if len(log_lines) > 0 else ""
    commit_date = log_lines[1] if len(log_lines) > 1 else ""
    commit_message = log_lines[2] if len(log_lines) > 2 else ""

    extractor_script = SCRIPTS_DIR / "ts_ast_extractor.mjs"
    node_bin = shutil.which("node")
    if not node_bin:
        raise RuntimeError("Node.js binary not found on PATH for TypeScript AST extraction.")

    rc_ast, ast_out, ast_err, ms_ast = _run_cmd(
        [node_bin, str(extractor_script), str(local_dir)],
        cwd=PROJECT_ROOT,
        timeout=120,
    )
    if rc_ast != 0:
        raise RuntimeError(f"AST extractor failed: {ast_err or ast_out}")

    ast_data = json.loads(ast_out)
    parsed_files: list[dict[str, Any]] = ast_data.get("files", [])

    source_files: list[dict[str, Any]] = []
    test_files: list[str] = []
    exported_symbols: list[dict[str, Any]] = []

    for f in parsed_files:
        rel_path = f["path"]
        if f.get("is_test"):
            test_files.append(rel_path)
        else:
            source_files.append(
                {
                    "path": rel_path,
                    "lines": f.get("lines", 0),
                    "bytes": f.get("bytes", 0),
                    "parser": f.get("parser"),
                    "export_count": len(f.get("exports", [])),
                    "exports": f.get("exports", []),
                    "imports": f.get("imports", []),
                }
            )
            for sym in f.get("exports", []):
                exported_symbols.append(
                    {
                        "name": sym["name"],
                        "kind": sym["kind"],
                        "file": rel_path,
                        "line": sym["line"],
                        "signature": sym["signature"],
                    }
                )

    tree, total_files = _collect_directory_tree(local_dir)
    package_info = _extract_package_info(local_dir)

    snapshot = RepositorySnapshot(
        repository_id=repo.id,
        commit_sha=active_sha,
        commit_message=commit_message,
        commit_author=commit_author,
        commit_date=commit_date,
        total_files=total_files,
        ts_file_count=len(parsed_files),
        test_file_count=len(test_files),
        symbol_count=len(exported_symbols),
        ts_compiler_available=bool(ast_data.get("ts_compiler_available", False)),
        package_info=package_info,
        directory_tree=tree,
        source_files=source_files,
        test_files=test_files,
        exported_symbols=exported_symbols,
    )
    db.add(snapshot)
    db.commit()
    db.refresh(snapshot)

    _record_run(
        db,
        stage="repository_analysis",
        command=[node_bin, "scripts/ts_ast_extractor.mjs", str(local_dir)],
        exit_code=0,
        duration_ms=ms_ast,
        output=(
            f"Analyzed {len(parsed_files)} TypeScript files, "
            f"{len(exported_symbols)} exported symbols, {len(test_files)} test files "
            f"(ts_compiler_available={snapshot.ts_compiler_available})"
        ),
        status="SUCCESS",
        details={
            "repository_id": repo.id,
            "snapshot_id": snapshot.id,
            "commit_sha": active_sha,
        },
    )
    return snapshot
