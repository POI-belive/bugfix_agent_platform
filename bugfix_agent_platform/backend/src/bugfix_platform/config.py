"""集中管理平台配置，避免环境变量散落在业务代码中。"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """平台运行配置。

    所有路径在加载后都会转换为绝对路径，后续模块不再猜测当前工作目录。
    """

    model_config = SettingsConfigDict(
        env_prefix="BUGFIX_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    agent_runtime: Literal["fake", "hermes"] = "fake"
    test_runner: Literal["fake", "sandbox_http"] = "fake"
    max_repair_iterations: int = Field(default=3, ge=1, le=10)
    min_validation_reviewers: int = Field(default=2, ge=1, le=10)
    max_changed_files: int = Field(default=50, ge=1, le=1000)
    max_patch_bytes: int = Field(default=500_000, ge=1_000, le=20_000_000)
    require_test_changes: bool = True
    targeted_test_timeout_seconds: float = Field(default=90, gt=0, le=600)
    validation_test_timeout_seconds: float = Field(default=300, gt=0, le=1800)
    retry_max_attempts: int = Field(default=3, ge=1, le=10)
    retry_initial_delay_seconds: float = Field(default=1.0, ge=0, le=60)
    retry_max_delay_seconds: float = Field(default=15.0, ge=0, le=300)
    retry_multiplier: float = Field(default=2.0, ge=1, le=10)
    retry_jitter_ratio: float = Field(default=0.1, ge=0, le=1)

    local_projects_root: Path = Path("sample_projects/python")
    runtime_root: Path = Path(".runtime")
    agent_workspace_root: Path = Path("/workspace-data")
    generated_skill_root: Path = Path(".runtime/hermes-generated-skills")

    hermes_base_url: str = "http://127.0.0.1:8642"
    hermes_fixer_base_url: str = "http://127.0.0.1:8643"
    hermes_api_key: SecretStr = SecretStr("")
    hermes_model: str = "deepseek-v4-pro"
    hermes_poll_interval_seconds: float = Field(default=2.0, ge=0.2, le=30)
    model_gateway_base_url: str = "http://127.0.0.1:8088"

    sandbox_base_url: str = "http://127.0.0.1:8090"
    sandbox_api_key: SecretStr = SecretStr("change-me-local-dev")
    sandbox_image: str = "bugfix-python-test:0.1.0"

    @model_validator(mode="after")
    def normalize_paths(self) -> Settings:
        """把相对路径统一解析到 backend 目录，保证 CLI 与测试行为一致。"""

        backend_root = Path(__file__).resolve().parents[2]
        if not self.local_projects_root.is_absolute():
            self.local_projects_root = (backend_root / self.local_projects_root).resolve()
        else:
            self.local_projects_root = self.local_projects_root.resolve()

        if not self.runtime_root.is_absolute():
            self.runtime_root = (backend_root / self.runtime_root).resolve()
        else:
            self.runtime_root = self.runtime_root.resolve()

        if not self.generated_skill_root.is_absolute():
            self.generated_skill_root = (backend_root / self.generated_skill_root).resolve()
        else:
            self.generated_skill_root = self.generated_skill_root.resolve()
        return self

    @property
    def workspace_root(self) -> Path:
        """返回宿主机上的运行工作区根目录。"""

        return self.runtime_root / "workspaces"

    @property
    def artifact_root(self) -> Path:
        """返回本地产物根目录。"""

        return self.runtime_root / "artifacts"

    @property
    def resource_root(self) -> Path:
        """返回 Agent Spec、Prompt 与 Schema 的资源目录。"""

        return Path(__file__).resolve().parent / "agents" / "resources"

    @property
    def project_skill_root(self) -> Path:
        """返回项目内置 Skill 根目录。"""

        return Path(__file__).resolve().parents[2] / "skills" / "project"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """返回进程级配置快照。测试可通过清理缓存重新加载环境变量。"""

    return Settings()
