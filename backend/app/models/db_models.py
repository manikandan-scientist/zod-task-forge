from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Repository(Base):
    __tablename__ = "repositories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    repo_url: Mapped[str] = mapped_column(String(500), unique=True, nullable=False)
    local_path: Mapped[str] = mapped_column(String(500), nullable=False)
    default_branch: Mapped[str] = mapped_column(String(100), default="main")
    baseline_commit_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    baseline_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    last_cloned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    snapshots: Mapped[list["RepositorySnapshot"]] = relationship(
        back_populates="repository", cascade="all, delete-orphan"
    )
    tasks: Mapped[list["GeneratedTask"]] = relationship(
        back_populates="repository", cascade="all, delete-orphan"
    )


class RepositorySnapshot(Base):
    __tablename__ = "repository_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    repository_id: Mapped[int] = mapped_column(
        ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    commit_sha: Mapped[str] = mapped_column(String(64), nullable=False)
    commit_message: Mapped[str] = mapped_column(Text, default="")
    commit_author: Mapped[str] = mapped_column(String(200), default="")
    commit_date: Mapped[str] = mapped_column(String(100), default="")
    total_files: Mapped[int] = mapped_column(Integer, default=0)
    ts_file_count: Mapped[int] = mapped_column(Integer, default=0)
    test_file_count: Mapped[int] = mapped_column(Integer, default=0)
    symbol_count: Mapped[int] = mapped_column(Integer, default=0)
    ts_compiler_available: Mapped[bool] = mapped_column(Boolean, default=False)
    package_info: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    directory_tree: Mapped[list[str]] = mapped_column(JSON, default=list)
    source_files: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    test_files: Mapped[list[str]] = mapped_column(JSON, default=list)
    exported_symbols: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    repository: Mapped["Repository"] = relationship(back_populates="snapshots")
    tasks: Mapped[list["GeneratedTask"]] = relationship(back_populates="snapshot")


class GeneratedTask(Base):
    __tablename__ = "generated_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    repository_id: Mapped[int] = mapped_column(
        ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    snapshot_id: Mapped[int] = mapped_column(
        ForeignKey("repository_snapshots.id", ondelete="CASCADE"), nullable=False
    )
    repository_name: Mapped[str] = mapped_column(String(200), nullable=False)
    baseline_commit_sha: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    difficulty: Mapped[str] = mapped_column(String(50), nullable=False)
    problem_description: Mapped[str] = mapped_column(Text, nullable=False)
    relevant_files: Mapped[list[str]] = mapped_column(JSON, default=list)
    target_symbols: Mapped[list[str]] = mapped_column(JSON, default=list)
    implementation_requirements: Mapped[list[str]] = mapped_column(JSON, default=list)
    acceptance_criteria: Mapped[list[str]] = mapped_column(JSON, default=list)
    expected_behavior: Mapped[str] = mapped_column(Text, nullable=False)
    test_requirements: Mapped[list[str]] = mapped_column(JSON, default=list)
    grounding_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    grounding_notes: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    generation_model: Mapped[str] = mapped_column(String(120), default="")
    status: Mapped[str] = mapped_column(String(50), default="GENERATED")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    repository: Mapped["Repository"] = relationship(back_populates="tasks")
    snapshot: Mapped["RepositorySnapshot"] = relationship(back_populates="tasks")
    reference_solutions: Mapped[list["ReferenceSolution"]] = relationship(
        back_populates="task", cascade="all, delete-orphan"
    )
    test_results: Mapped[list["TestResult"]] = relationship(
        back_populates="task", cascade="all, delete-orphan"
    )
    harbor_packages: Mapped[list["HarborPackage"]] = relationship(
        back_populates="task", cascade="all, delete-orphan"
    )
    validation_reports: Mapped[list["ValidationReport"]] = relationship(
        back_populates="task", cascade="all, delete-orphan"
    )


class ReferenceSolution(Base):
    __tablename__ = "reference_solutions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_db_id: Mapped[int] = mapped_column(
        ForeignKey("generated_tasks.id", ondelete="CASCADE"), nullable=False
    )
    worktree_path: Mapped[str] = mapped_column(String(500), nullable=False)
    branch_name: Mapped[str] = mapped_column(String(200), nullable=False)
    baseline_commit_sha: Mapped[str] = mapped_column(String(64), nullable=False)
    solution_commit_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    patch_sha256: Mapped[str] = mapped_column(String(64), default="")
    patch_diff: Mapped[str] = mapped_column(Text, default="")
    modified_files: Mapped[list[str]] = mapped_column(JSON, default=list)
    summary: Mapped[str] = mapped_column(Text, default="")
    generation_model: Mapped[str] = mapped_column(String(120), default="")
    applies_cleanly: Mapped[bool] = mapped_column(Boolean, default=False)
    tests_passed: Mapped[bool] = mapped_column(Boolean, default=False)
    test_summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    task: Mapped["GeneratedTask"] = relationship(back_populates="reference_solutions")


class TestResult(Base):
    __tablename__ = "test_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_db_id: Mapped[int] = mapped_column(
        ForeignKey("generated_tasks.id", ondelete="CASCADE"), nullable=False
    )
    test_file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    test_code: Mapped[str] = mapped_column(Text, nullable=False)
    existing_test_files: Mapped[list[str]] = mapped_column(JSON, default=list)
    baseline_exit_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    baseline_output: Mapped[str] = mapped_column(Text, default="")
    baseline_passed: Mapped[bool] = mapped_column(Boolean, default=False)
    reference_exit_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reference_output: Mapped[str] = mapped_column(Text, default="")
    reference_passed: Mapped[bool] = mapped_column(Boolean, default=False)
    regression_exit_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    regression_output: Mapped[str] = mapped_column(Text, default="")
    regression_passed: Mapped[bool] = mapped_column(Boolean, default=False)
    baseline_failed_as_expected: Mapped[bool] = mapped_column(Boolean, default=False)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    task: Mapped["GeneratedTask"] = relationship(back_populates="test_results")


class HarborPackage(Base):
    __tablename__ = "harbor_packages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_db_id: Mapped[int] = mapped_column(
        ForeignKey("generated_tasks.id", ondelete="CASCADE"), nullable=False
    )
    package_name: Mapped[str] = mapped_column(String(200), nullable=False)
    package_dir: Mapped[str] = mapped_column(String(500), nullable=False)
    harbor_version: Mapped[str] = mapped_column(String(50), default="0.25.0")
    schema_version: Mapped[str] = mapped_column(String(20), default="1.4")
    task_toml: Mapped[str] = mapped_column(Text, default="")
    lint_passed: Mapped[bool] = mapped_column(Boolean, default=False)
    lint_findings: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    docker_available: Mapped[bool] = mapped_column(Boolean, default=False)
    execution_status: Mapped[str] = mapped_column(String(64), default="PACKAGED_UNVERIFIED")
    execution_output: Mapped[str] = mapped_column(Text, default="")
    reward_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    files_manifest: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    task: Mapped["GeneratedTask"] = relationship(back_populates="harbor_packages")


class ExecutionRun(Base):
    __tablename__ = "execution_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    stage: Mapped[str] = mapped_column(String(100), nullable=False)
    command: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(50), nullable=False)
    exit_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    output_log: Mapped[str] = mapped_column(Text, default="")
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ValidationReport(Base):
    __tablename__ = "validation_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_db_id: Mapped[int] = mapped_column(
        ForeignKey("generated_tasks.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    checks: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    passed_checks: Mapped[int] = mapped_column(Integer, default=0)
    total_checks: Mapped[int] = mapped_column(Integer, default=0)
    overall_quality_score: Mapped[float] = mapped_column(Float, default=0.0)
    quality_dimensions: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    scoring_methodology: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    summary: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    task: Mapped["GeneratedTask"] = relationship(back_populates="validation_reports")


class AppSettings(Base):
    __tablename__ = "app_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    value: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
