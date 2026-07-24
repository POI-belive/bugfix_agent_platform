"""把声明式 Agent 配置转换为 Runtime 请求。"""

from __future__ import annotations

import json
from typing import Any

from bugfix_platform.agents.catalog import AgentCatalog
from bugfix_platform.application.ports.agent_runtime import (
    AgentRequest,
    AgentRuntime,
    ProgressCallback,
)
from bugfix_platform.domain.models import AgentResult, WorkspaceRef


class AgentService:
    """节点调用专业 Agent 的唯一入口。"""

    def __init__(self, catalog: AgentCatalog, runtime: AgentRuntime) -> None:
        self._catalog = catalog
        self._runtime = runtime

    async def execute(
        self,
        *,
        agent_id: str,
        run_id: str,
        node_id: str,
        workspace: WorkspaceRef,
        variables: dict[str, Any],
        on_progress: ProgressCallback | None = None,
    ) -> AgentResult:
        """渲染 Prompt、附加输出约束并调用 Runtime。"""

        spec = self._catalog.get(agent_id)
        schema = self._catalog.output_schema(agent_id)
        system, task = self._catalog.render(agent_id, variables)
        schema_text = json.dumps(schema, ensure_ascii=False, indent=2)
        tool_text = "、".join(spec.tools) if spec.tools else "无"
        instructions = (
            f"{system}\n\n"
            f"本角色允许使用的工具：{tool_text}。不得调用未列出的工具。"
            f"只能访问工作区 {workspace.agent_path}。\n\n"
            "你必须只返回一个符合下列 JSON Schema 的 JSON 对象，不要使用 Markdown 代码块：\n"
            f"{schema_text}"
        )
        request = AgentRequest(
            run_id=run_id,
            node_id=node_id,
            role=spec.role,
            instructions=instructions,
            task=task,
            output_schema=schema,
            workspace=workspace,
            timeout_seconds=spec.timeout_seconds,
            metadata={
                "agent_id": spec.id,
                "profile": spec.profile,
                "tools": spec.tools,
                "project_skills": spec.project_skills,
                "generated_skills": spec.generated_skills,
                "context": variables,
            },
        )
        return await self._runtime.execute(request, on_progress)
