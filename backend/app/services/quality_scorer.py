from __future__ import annotations

from typing import Any


SCORING_METHODOLOGY = {
    "description": (
        "Deterministic weighted average computed strictly from verified repository AST data, "
        "automated baseline-vs-reference Vitest execution, regression safety checks, and Harbor v0.25.0 validation."
    ),
    "weights": {
        "task_clarity": 0.15,
        "repository_relevance": 0.15,
        "implementation_feasibility": 0.15,
        "test_coverage": 0.20,
        "regression_safety": 0.15,
        "reproducibility": 0.10,
        "technical_complexity": 0.10,
    },
    "rules": {
        "task_clarity": "Evaluates description length, non-empty implementation requirements, and acceptance criteria count.",
        "repository_relevance": "Evaluates verified file existence and AST symbol grounding against the cloned repository.",
        "implementation_feasibility": "Evaluates whether an independent reference solution was built and applies cleanly via git apply --check.",
        "test_coverage": "Awards full points only when baseline fails as expected AND reference implementation passes Vitest.",
        "regression_safety": "Evaluates existing repository regression test execution exit codes against the reference solution.",
        "reproducibility": "Evaluates commit SHA pinning, Harbor v0.25.0 task.toml lint pass, and Docker execution verification.",
        "technical_complexity": "Derived from difficulty tier, modified files count, and diff size (lines changed).",
    },
}


def compute_quality_score(
    *,
    task: Any,
    checks: list[dict[str, Any]],
    solution: Any | None,
    test_result: Any | None,
    harbor_pkg: Any | None,
) -> tuple[float, dict[str, float]]:
    # 1. Task Clarity
    req_count = len(task.implementation_requirements or [])
    crit_count = len(task.acceptance_criteria or [])
    desc_ok = len((task.problem_description or "").strip()) >= 80
    clarity = (40.0 if desc_ok else 15.0) + min(req_count, 3) * 10.0 + min(crit_count, 3) * 10.0

    # 2. Repository Relevance
    grounding = task.grounding_notes or {}
    verified_files = len(grounding.get("verified_files", task.relevant_files or []))
    missing_files = len(grounding.get("missing_files", []))
    verified_syms = len(grounding.get("verified_symbols", task.target_symbols or []))
    relevance = 0.0
    if verified_files > 0 and missing_files == 0:
        relevance += 60.0
    elif verified_files > 0:
        relevance += 30.0
    if verified_syms > 0:
        relevance += min(verified_syms * 20.0, 40.0)

    # 3. Implementation Feasibility
    feasibility = 0.0
    if solution is not None:
        feasibility += 40.0
        if solution.applies_cleanly:
            feasibility += 40.0
        if solution.solution_commit_sha:
            feasibility += 20.0

    # 4. Test Coverage
    test_coverage = 0.0
    if test_result is not None:
        test_coverage += 20.0
        if test_result.reference_passed:
            test_coverage += 45.0
        if test_result.baseline_failed_as_expected:
            test_coverage += 35.0

    # 5. Regression Safety
    regression_safety = 0.0
    if test_result is not None:
        if test_result.regression_passed:
            regression_safety = 100.0 if test_result.existing_test_files else 75.0
        else:
            regression_safety = 20.0

    # 6. Reproducibility
    reproducibility = 20.0 if len(task.baseline_commit_sha or "") == 40 else 0.0
    if harbor_pkg is not None:
        reproducibility += 30.0
        if harbor_pkg.lint_passed:
            reproducibility += 30.0
        if harbor_pkg.execution_status == "EXECUTED_PASSED":
            reproducibility += 20.0

    # 7. Technical Complexity
    diff_lines = len((solution.patch_diff or "").splitlines()) if solution else 0
    diff_file_count = len(solution.modified_files or []) if solution else 0
    base_diff_score = {"easy": 55.0, "medium": 75.0, "hard": 90.0}.get(task.difficulty, 70.0)
    complexity = min(100.0, base_diff_score + min(diff_file_count * 5.0, 10.0) if diff_lines > 0 else 40.0)

    dimensions = {
        "task_clarity": round(min(100.0, clarity), 1),
        "repository_relevance": round(min(100.0, relevance), 1),
        "implementation_feasibility": round(min(100.0, feasibility), 1),
        "test_coverage": round(min(100.0, test_coverage), 1),
        "regression_safety": round(min(100.0, regression_safety), 1),
        "reproducibility": round(min(100.0, reproducibility), 1),
        "technical_complexity": round(min(100.0, complexity), 1),
    }

    weights = SCORING_METHODOLOGY["weights"]
    overall = sum(dimensions[k] * weights[k] for k in weights)
    return round(overall, 2), dimensions
