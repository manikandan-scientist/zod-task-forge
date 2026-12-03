from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class CloneRepoRequest(BaseModel):
    repo_url: str = Field(default="https://github.com/colinhacks/zod")
    branch: str = Field(default="main")
    baseline_commit_sha: str | None = Field(default=None)
    install_dependencies: bool = Field(default=True)


class VerifyCommitRequest(BaseModel):
    repository_id: int
    commit_sha: str = Field(min_length=7, max_length=64)


class AnalyzeRepoRequest(BaseModel):
    repository_id: int
    commit_sha: str | None = None


class GenerateTaskRequest(BaseModel):
    snapshot_id: int
    category: str
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    count: int = Field(default=1, ge=1, le=5)
    focus_file: str | None = None
    custom_guidance: str | None = None


class HarborPackageRequest(BaseModel):
    task_id: str
    verifier_mode: Literal["separate", "shared"] = "separate"
    author_name: str = "ZOD TASKFORGE AI"
    author_email: str = "taskforge@example.com"


class HarborExecuteRequest(BaseModel):
    task_id: str
    agent: str = "oracle"


class SettingsUpdateRequest(BaseModel):
    default_repo_url: str | None = None
    default_branch: str | None = None
    pinned_commit_sha: str | None = None
    gemini_model: str | None = None
    harbor_verifier_mode: Literal["separate", "shared"] | None = None
    test_timeout_sec: int | None = Field(default=None, ge=30, le=1800)


class EnvironmentCapabilities(BaseModel):
    git_available: bool
    node_available: bool
    bun_available: bool
    npm_available: bool
    docker_available: bool
    harbor_cli_available: bool
    harbor_version: str | None
    gemini_configured: bool
    gemini_model: str
    timestamp: datetime


class HealthResponse(BaseModel):
    status: str
    database_connected: bool
    capabilities: EnvironmentCapabilities


class ExportCollectionRequest(BaseModel):
    task_ids: list[str] | None = None
    include_solutions: bool = True
    include_validation: bool = True
    format: Literal["json"] = "json"
    extra: dict[str, Any] = Field(default_factory=dict)
