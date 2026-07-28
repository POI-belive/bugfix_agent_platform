"""把声明式 Agent 配置转换为 Runtime 请求。"""

from __future__ import annotations

import asyncio
import json
from typing import Any

from bugfix_platform.agents.catalog import AgentCatalog, AgentSpec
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

        # YAML、JSON Schema 和 Prompt 都来自本地文件，统一在线程池加载，
        # 避免异步 LangGraph 节点在 ASGI 事件循环中执行同步磁盘 I/O。
        spec, schema, system, task = await asyncio.to_thread(
            self._load_resources,
            agent_id,
            variables,
        )
        schema_text = json.dumps(schema, ensure_ascii=False, indent=2)
        tool_text = "、".join(spec.tools) if spec.tools else "无"
        tool_policy = (
            f"本角色只允许使用这些工具：{tool_text}。不得调用未列出的工具。"
            if spec.tools
            else (
                "本角色没有任何工具权限。禁止调用终端、文件、浏览器、记忆或 Skill "
                "工具，只能根据任务正文中平台提供的证据完成判断。"
            )
        )
        skill_policy = (
            "可以读取项目 Skill；" if spec.project_skills else "禁止读取项目 Skill；"
        ) + (
            "可以读取或维护 Hermes 生成 Skill。"
            if spec.generated_skills
            else "禁止读取、创建或修改 Hermes 生成 Skill。"
        )
        workspace_policy = (
            f"只能访问工作区 {workspace.agent_path}。" if spec.tools else ""
        )
        instructions = (
            f"{system}\n\n"
            f"{tool_policy}{skill_policy}{workspace_policy}\n\n"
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
                "retry": spec.retry.model_dump(mode="json"),
                "context": variables,
            },
        )
        return await self._runtime.execute(request, on_progress)

    def _load_resources(
        self,
        agent_id: str,
        variables: dict[str, Any],
    ) -> tuple[AgentSpec, dict[str, Any], str, str]:
        """同步加载并渲染 Agent 资源；调用方负责把本方法放入线程池。"""

        spec = self._catalog.get(agent_id)
        schema = self._catalog.output_schema(agent_id)
        system, task = self._catalog.render(agent_id, variables)
        return spec, schema, system, task
