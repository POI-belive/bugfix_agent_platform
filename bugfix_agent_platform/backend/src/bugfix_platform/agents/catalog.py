"""加载 Agent Spec、Prompt 与输出 Schema。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

import yaml
from jinja2 import Environment, StrictUndefined
from pydantic import BaseModel, Field


class PromptSpec(BaseModel):
    """一个 Agent 使用的 Prompt 文件。"""

    system: str
    task: str


class RetrySpec(BaseModel):
    """单个 Agent 可覆盖的平台默认重试策略。"""

    max_attempts: int = Field(default=3, ge=1, le=10)
    initial_delay_seconds: float = Field(default=1.0, ge=0, le=60)
    max_delay_seconds: float = Field(default=15.0, ge=0, le=300)
    multiplier: float = Field(default=2.0, ge=1, le=10)
    jitter_ratio: float = Field(default=0.1, ge=0, le=1)


class AgentSpec(BaseModel):
    """从 YAML 加载的专业 Agent 配置。"""

    id: str
    role: str
    runtime: str = "hermes"
    profile: str = "bugfix-shared"
    prompt: PromptSpec
    output_schema: str
    timeout_seconds: float = Field(default=300, gt=0)
    retry: RetrySpec = Field(default_factory=RetrySpec)
    tools: list[str] = Field(default_factory=list)
    project_skills: bool = True
    generated_skills: bool = True


class AgentCatalog:
    """集中读取 Agent 资源，节点代码只按 Agent ID 使用。"""

    def __init__(self, resource_root: Path) -> None:
        self._root = resource_root.resolve()
        self._spec_cache: dict[str, AgentSpec] = {}
        self._schema_cache: dict[str, dict[str, Any]] = {}
        self._jinja = Environment(
            undefined=StrictUndefined,
            autoescape=False,
            keep_trailing_newline=True,
        )

    def _safe_path(self, relative_path: str) -> Path:
        """限制资源路径只能位于 Agent 资源目录内。"""

        path = (self._root / relative_path).resolve()
        if not path.is_relative_to(self._root):
            raise ValueError(f"Agent 资源路径越界：{relative_path}")
        return path

    def get(self, agent_id: str) -> AgentSpec:
        """按 ID 加载并校验 Agent YAML。"""

        if agent_id in self._spec_cache:
            return self._spec_cache[agent_id]
        spec_path = self._safe_path(f"specs/{agent_id}.yaml")
        raw = yaml.safe_load(spec_path.read_text(encoding="utf-8"))
        spec = AgentSpec.model_validate(raw)
        self._spec_cache[agent_id] = spec
        return spec

    def output_schema(self, agent_id: str) -> dict[str, Any]:
        """加载 Agent 的 JSON Schema。"""

        if agent_id in self._schema_cache:
            return self._schema_cache[agent_id]
        spec = self.get(agent_id)
        schema = cast(
            dict[str, Any],
            json.loads(self._safe_path(spec.output_schema).read_text(encoding="utf-8")),
        )
        self._schema_cache[agent_id] = schema
        return schema

    def render(self, agent_id: str, variables: dict[str, Any]) -> tuple[str, str]:
        """渲染 System Prompt 和 Task Prompt。"""

        spec = self.get(agent_id)
        system_source = self._safe_path(spec.prompt.system).read_text(encoding="utf-8")
        task_source = self._safe_path(spec.prompt.task).read_text(encoding="utf-8")
        system = self._jinja.from_string(system_source).render(**variables)
        task = self._jinja.from_string(task_source).render(**variables)
        return system, task
