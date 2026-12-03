from __future__ import annotations

import json
import os
import re
import time
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.config import GENERATED_TASKS_DIR, TASK_CATEGORIES
from app.models.db_models import ExecutionRun, GeneratedTask, Repository, RepositorySnapshot
from app.services.gemini_client import generate_structured_json


def _select_candidate_files(
    snapshot: RepositorySnapshot,
    repo_dir: Path,
    focus_file: str | None = None,
) -> list[dict[str, Any]]:
    source_files = snapshot.source_files or []
    if focus_file:
        matched = [f for f in source_files if f["path"] == focus_file]
        if not matched:
            raise ValueError(
                f"Focus file '{focus_file}' was not found in snapshot {snapshot.id}."
            )
        candidates = matched
    else:
        # Prefer substantive implementation files with exported symbols
        candidates = [
            f
            for f in source_files
            if f.get("export_count", 0) > 0
            and 25 <= f.get("lines", 0) <= 900
            and not f["path"].endswith("/index.ts")
            and "bench" not in f["path"]
        ]
        if not candidates:
            candidates = [f for f in source_files if f.get("export_count", 0) > 0]
        # Prefer core Zod packages if monorepo
        zod_src = [
            f for f in candidates if f["path"].startswith("packages/zod/src/")
        ]
        if zod_src:
            candidates = zod_src

    selected: list[dict[str, Any]] = []
    for f in candidates[:6]:
        abs_file = (repo_dir / f["path"]).resolve()
        if not str(abs_file).startswith(str(repo_dir.resolve()) + os.sep):
            continue
        if abs_file.is_file():
            content = abs_file.read_text(encoding="utf-8", errors="replace")
            selected.append(
                {
                    "path": f["path"],
                    "exports": f.get("exports", []),
                    "content": content[:7500],
                }
            )
    if not selected:
        raise ValueError("No readable TypeScript source files found in snapshot.")
    return selected


def _verify_task_grounding(
    *,
    task_payload: dict[str, Any],
    snapshot: RepositorySnapshot,
    repo_dir: Path,
) -> tuple[bool, list[str], list[str], dict[str, Any]]:
    all_source_paths = {f["path"] for f in (snapshot.source_files or [])}
    symbols_by_file: dict[str, set[str]] = {}
    all_symbols: set[str] = set()
    for sym in snapshot.exported_symbols or []:
        symbols_by_file.setdefault(sym["file"], set()).add(sym["name"])
        all_symbols.add(sym["name"])

    verified_files: list[str] = []
    missing_files: list[str] = []
    for rel in task_payload.get("relevant_files", []):
        rel_clean = rel.strip().lstrip("./")
        abs_p = (repo_dir / rel_clean).resolve()
        if (
            rel_clean in all_source_paths
            and str(abs_p).startswith(str(repo_dir.resolve()) + os.sep)
            and abs_p.is_file()
        ):
            verified_files.append(rel_clean)
        else:
            missing_files.append(rel_clean)

    verified_symbols: list[str] = []
    missing_symbols: list[str] = []
    file_texts = ""
    for vf in verified_files:
        p = repo_dir / vf
        if p.is_file():
            file_texts += "\n" + p.read_text(encoding="utf-8", errors="replace")

    for sym_name in task_payload.get("target_symbols", []):
        s = sym_name.strip()
        if not s:
            continue
        in_ast = s in all_symbols
        in_source = bool(re.search(rf"\b{re.escape(s)}\b", file_texts))
        if in_ast or in_source:
            verified_symbols.append(s)
        else:
            missing_symbols.append(s)

    grounding_ok = len(verified_files) > 0 and len(missing_files) == 0 and len(verified_symbols) > 0
    notes = {
        "verified_files": verified_files,
        "missing_files": missing_files,
        "verified_symbols": verified_symbols,
        "missing_symbols": missing_symbols,
    }
    return grounding_ok, verified_files, verified_symbols, notes


def generate_tasks(
    db: Session,
    *,
    snapshot_id: int,
    category: str,
    difficulty: str = "medium",
    count: int = 1,
    focus_file: str | None = None,
    custom_guidance: str | None = None,
) -> list[GeneratedTask]:
    if category not in TASK_CATEGORIES:
        raise ValueError(f"Unsupported task category '{category}'.")

    snapshot = (
        db.query(RepositorySnapshot)
        .filter(RepositorySnapshot.id == snapshot_id)
        .first()
    )
    if not snapshot:
        raise ValueError(f"Snapshot {snapshot_id} not found.")
    repo = db.query(Repository).filter(Repository.id == snapshot.repository_id).first()
    if not repo:
        raise ValueError("Parent repository not found.")

    repo_dir = Path(repo.local_path)
    if not repo_dir.is_dir():
        raise ValueError("Cloned repository directory does not exist on disk.")

    started = time.monotonic()
    candidates = _select_candidate_files(snapshot, repo_dir, focus_file=focus_file)

    context_blocks = []
    for c in candidates:
        exports_str = ", ".join(
            f"{e['name']} ({e['kind']} L{e['line']})" for e in c["exports"][:25]
        )
        context_blocks.append(
            f"### FILE: {c['path']}\nEXPORTED SYMBOLS: {exports_str}\n```ts\n{c['content']}\n```"
        )

    prompt = (
        f"Generate {count} distinct, realistic, self-contained software engineering coding task(s) "
        f"for repository '{repo.name}' ({repo.repo_url}) at baseline commit {snapshot.commit_sha}.\n"
        f"Category: {category}\n"
        f"Difficulty: {difficulty}\n"
        + (f"Additional guidance: {custom_guidance}\n" if custom_guidance else "")
        + "\nSTRICT GROUNDING RULES:\n"
        "1. Reference ONLY exact file paths and exact exported symbol names shown in the context below.\n"
        "2. Do NOT invent files, classes, functions, or APIs that are not present in the context.\n"
        "3. Do NOT include the solution implementation or diff in the problem description.\n"
        "4. Each task must be concrete, testable via Vitest unit tests, and realistic for Zod.\n\n"
        + "\n\n".join(context_blocks)
    )

    schema = {
        "type": "OBJECT",
        "properties": {
            "tasks": {
                "type": "ARRAY",
                "items": {
                    "type": "OBJECT",
                    "properties": {
                        "title": {"type": "STRING"},
                        "problem_description": {"type": "STRING"},
                        "relevant_files": {
                            "type": "ARRAY",
                            "items": {"type": "STRING"},
                        },
                        "target_symbols": {
                            "type": "ARRAY",
                            "items": {"type": "STRING"},
                        },
                        "implementation_requirements": {
                            "type": "ARRAY",
                            "items": {"type": "STRING"},
                        },
                        "acceptance_criteria": {
                            "type": "ARRAY",
                            "items": {"type": "STRING"},
                        },
                        "expected_behavior": {"type": "STRING"},
                        "test_requirements": {
                            "type": "ARRAY",
                            "items": {"type": "STRING"},
                        },
                    },
                    "required": [
                        "title",
                        "problem_description",
                        "relevant_files",
                        "target_symbols",
                        "implementation_requirements",
                        "acceptance_criteria",
                        "expected_behavior",
                        "test_requirements",
                    ],
                },
            }
        },
        "required": ["tasks"],
    }

    system_instruction = (
        "You are a principal TypeScript compiler and library engineer creating benchmark coding tasks "
        "from real open-source repositories. Every referenced file path and symbol MUST come verbatim "
        "from the provided repository context. Never leak solution code in problem descriptions."
    )

    result, used_model = generate_structured_json(
        prompt=prompt,
        system_instruction=system_instruction,
        response_schema=schema,
    )

    raw_tasks = result.get("tasks", [])
    if not raw_tasks:
        raise RuntimeError("Gemini returned zero tasks.")

    created: list[GeneratedTask] = []
    for item in raw_tasks[:count]:
        grounding_ok, verified_files, verified_symbols, notes = _verify_task_grounding(
            task_payload=item,
            snapshot=snapshot,
            repo_dir=repo_dir,
        )
        if not verified_files:
            raise ValueError(
                f"Generated task '{item.get('title')}' referenced nonexistent files: {notes['missing_files']}"
            )

        slug_part = re.sub(r"[^a-z0-9]+", "-", item["title"].lower()).strip("-")[:32]
        task_id = f"zod-{slug_part}-{uuid.uuid4().hex[:6]}"

        task_row = GeneratedTask(
            task_id=task_id,
            repository_id=repo.id,
            snapshot_id=snapshot.id,
            repository_name=repo.name,
            baseline_commit_sha=snapshot.commit_sha,
            title=item["title"].strip(),
            category=category,
            difficulty=difficulty,
            problem_description=item["problem_description"].strip(),
            relevant_files=verified_files,
            target_symbols=verified_symbols or item.get("target_symbols", []),
            implementation_requirements=[
                str(x).strip() for x in item.get("implementation_requirements", []) if str(x).strip()
            ],
            acceptance_criteria=[
                str(x).strip() for x in item.get("acceptance_criteria", []) if str(x).strip()
            ],
            expected_behavior=item["expected_behavior"].strip(),
            test_requirements=[
                str(x).strip() for x in item.get("test_requirements", []) if str(x).strip()
            ],
            grounding_verified=grounding_ok,
            grounding_notes=notes,
            generation_model=used_model,
            status="GENERATED",
        )
        db.add(task_row)
        db.commit()
        db.refresh(task_row)

        artifact_path = GENERATED_TASKS_DIR / f"{task_id}.json"
        artifact_path.write_text(
            json.dumps(
                {
                    "task_id": task_row.task_id,
                    "title": task_row.title,
                    "repository_name": task_row.repository_name,
                    "repository_url": repo.repo_url,
                    "baseline_commit_sha": task_row.baseline_commit_sha,
                    "category": task_row.category,
                    "difficulty": task_row.difficulty,
                    "relevant_files": task_row.relevant_files,
                    "target_symbols": task_row.target_symbols,
                    "problem_description": task_row.problem_description,
                    "implementation_requirements": task_row.implementation_requirements,
                    "acceptance_criteria": task_row.acceptance_criteria,
                    "expected_behavior": task_row.expected_behavior,
                    "test_requirements": task_row.test_requirements,
                    "grounding_verified": task_row.grounding_verified,
                    "grounding_notes": task_row.grounding_notes,
                    "generation_model": task_row.generation_model,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        created.append(task_row)

    elapsed_ms = int((time.monotonic() - started) * 1000)
    db.add(
        ExecutionRun(
            task_id=created[0].task_id if len(created) == 1 else None,
            stage="task_generation",
            command=f"gemini:{used_model} snapshot={snapshot_id} category={category}",
            status="SUCCESS",
            exit_code=0,
            duration_ms=elapsed_ms,
            output_log=f"Generated {len(created)} repository-grounded task(s) at commit {snapshot.commit_sha}",
            details={"task_ids": [t.task_id for t in created]},
        )
    )
    db.commit()
    return created
