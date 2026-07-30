"""面向自有前端的 Agent Server 自定义路由。

这些接口只提供业务展示所需的只读数据。Thread、Run、State 与流式事件仍由
LangGraph 官方接口负责，避免在平台层重复实现编排协议。
"""

import asyncio
import hashlib
import re
from pathlib import Path
from typing import Any, Literal

import httpx
import yaml
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field, SecretStr

from bugfix_platform.config import get_settings
from bugfix_platform.model_gateway.config import (
    ModelGatewayConfigStore,
    ModelGatewayConfigUpdate,
    ModelProvider,
    default_base_url,
    default_gateway_config_path,
    default_model,
)

_RUN_ID_PATTERN = re.compile(r"^[a-fA-F0-9]{32}$")
_ARTIFACT_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")

app = FastAPI(
    title="BugFix Platform UI API",
    version="0.1.0",
    docs_url=None,
    redoc_url=None,
)


class ProjectItem(BaseModel):
    """前端可选择的白名单项目。"""

    id: str
    label: str
    relative_path: str
    language: Literal["python"] = "python"
    description: str = ""
    default_test_command: list[str] = Field(
        default_factory=lambda: ["python", "-m", "pytest", "-q"]
    )


class ProjectListResponse(BaseModel):
    """项目列表响应。"""

    items: list[ProjectItem]


class ServiceHealth(BaseModel):
    """单个外部组件的健康状态。"""

    id: str
    label: str
    status: Literal["healthy", "unhealthy", "disabled"]
    latency_ms: int | None = None
    message: str = ""


class HealthResponse(BaseModel):
    """平台健康状态。"""

    status: Literal["healthy", "degraded"]
    services: list[ServiceHealth]


class ArtifactItem(BaseModel):
    """可下载的运行产物。"""

    id: str
    label: str
    content_type: str
    size_bytes: int


class ArtifactListResponse(BaseModel):
    """产物列表响应。"""

    items: list[ArtifactItem]


class ModelConfigResponse(BaseModel):
    """模型供应商配置状态，不回传明文密钥。"""

    provider: ModelProvider = "deepseek"
    api_key_configured: bool
    api_key_hint: str = ""
    base_url: str = "https://api.deepseek.com"
    model: str = "deepseek-v4-pro"
    anthropic_version: str = "2023-06-01"
    restart_required: bool = False
    restart_command: str = "./scripts/start_dependencies.sh"


class ModelConfigUpdate(BaseModel):
    """前端可更新的模型配置。空密钥表示保持原值。"""

    provider: ModelProvider = "deepseek"
    api_key: SecretStr | None = Field(default=None, max_length=500)
    base_url: str = Field(default="", max_length=500)
    model: str = Field(default="", max_length=120)
    anthropic_version: str = Field(default="2023-06-01", max_length=40)


class ModelProviderItem(BaseModel):
    """前端可选择的模型供应商。"""

    provider: ModelProvider
    label: str
    default_base_url: str
    default_model: str


class ModelProviderListResponse(BaseModel):
    """模型供应商列表。"""

    items: list[ModelProviderItem]


@app.get("/platform/api/v1/projects", response_model=ProjectListResponse)
async def list_projects() -> ProjectListResponse:
    """返回白名单根目录下的一级 Python 项目。"""

    return ProjectListResponse(items=await asyncio.to_thread(_scan_projects))


@app.get("/platform/api/v1/workflows/{workflow_id}/ui-definition")
async def get_workflow_ui_definition(workflow_id: str) -> dict[str, Any]:
    """返回独立于拓扑代码的前端展示元数据。"""

    if workflow_id != "bugfix":
        raise HTTPException(status_code=404, detail="未找到指定工作流")
    payload, digest = await asyncio.to_thread(_load_ui_definition)
    return {**payload, "graph_version": f"sha256:{digest}"}


@app.get("/platform/api/v1/health", response_model=HealthResponse)
async def get_platform_health() -> HealthResponse:
    """并行探测当前配置实际启用的 Agent 与 Sandbox 服务。"""

    settings = get_settings()
    probes: list[tuple[str, str, str, bool]] = [
        (
            "hermes-readonly",
            "Hermes Readonly",
            f"{settings.hermes_base_url.rstrip('/')}/health",
            settings.agent_runtime == "hermes",
        ),
        (
            "hermes-fixer",
            "Hermes Fixer",
            f"{settings.hermes_fixer_base_url.rstrip('/')}/health",
            settings.agent_runtime == "hermes",
        ),
        (
            "model-gateway",
            "Model Gateway",
            f"{settings.model_gateway_base_url.rstrip('/')}/health",
            settings.agent_runtime == "hermes",
        ),
        (
            "sandbox-runner",
            "Sandbox Runner",
            f"{settings.sandbox_base_url.rstrip('/')}/health",
            settings.test_runner == "sandbox_http",
        ),
    ]
    async with httpx.AsyncClient(timeout=3) as client:
        services = await asyncio.gather(
            *(
                _probe_service(client, service_id, label, url, enabled)
                for service_id, label, url, enabled in probes
            )
        )
    degraded = any(service.status == "unhealthy" for service in services)
    return HealthResponse(
        status="degraded" if degraded else "healthy",
        services=services,
    )


@app.get("/platform/api/v1/model-config", response_model=ModelConfigResponse)
async def get_model_config() -> ModelConfigResponse:
    """读取模型配置状态；密钥只返回是否存在和掩码。"""

    return await asyncio.to_thread(_read_model_config)


@app.get("/platform/api/v1/model-providers", response_model=ModelProviderListResponse)
async def list_model_providers() -> ModelProviderListResponse:
    """返回网关当前支持的模型供应商。"""

    return ModelProviderListResponse(
        items=[
            ModelProviderItem(
                provider="deepseek",
                label="DeepSeek",
                default_base_url=default_base_url("deepseek"),
                default_model=default_model("deepseek"),
            ),
            ModelProviderItem(
                provider="openai",
                label="OpenAI",
                default_base_url=default_base_url("openai"),
                default_model=default_model("openai"),
            ),
            ModelProviderItem(
                provider="anthropic",
                label="Claude / Anthropic",
                default_base_url=default_base_url("anthropic"),
                default_model=default_model("anthropic"),
            ),
        ]
    )


@app.put("/platform/api/v1/model-config", response_model=ModelConfigResponse)
async def update_model_config(payload: ModelConfigUpdate) -> ModelConfigResponse:
    """更新模型网关配置；新请求会立即读取最新配置。"""

    return await asyncio.to_thread(_update_model_config, payload)


@app.get(
    "/platform/api/v1/runs/{run_id}/artifacts",
    response_model=ArtifactListResponse,
)
async def list_artifacts(run_id: str) -> ArtifactListResponse:
    """按业务 Run ID 列出安全可读的产物。"""

    directory = _artifact_directory(run_id)
    if not directory.is_dir():
        return ArtifactListResponse(items=[])
    items = await asyncio.to_thread(_list_artifacts, directory)
    return ArtifactListResponse(items=items)


@app.get("/platform/api/v1/runs/{run_id}/artifacts/{artifact_id}")
async def read_artifact(run_id: str, artifact_id: str) -> PlainTextResponse:
    """读取单个文本产物，不接受任意文件系统路径。"""

    if not _ARTIFACT_ID_PATTERN.fullmatch(artifact_id):
        raise HTTPException(status_code=400, detail="产物 ID 不合法")
    target = (_artifact_directory(run_id) / artifact_id).resolve()
    if not target.is_relative_to(_artifact_directory(run_id)) or not target.is_file():
        raise HTTPException(status_code=404, detail="产物不存在")
    try:
        content = await asyncio.to_thread(target.read_text, encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=415, detail="当前只支持文本产物") from exc
    media_type = "application/json" if target.suffix == ".json" else "text/plain"
    return PlainTextResponse(content, media_type=media_type)


@app.get("/platform/api/v1/runs/{run_id}/diff")
async def read_diff(
    run_id: str,
    max_chars: int = Query(default=500_000, ge=1_000, le=2_000_000),
) -> dict[str, Any]:
    """读取已生成的 Patch，并明确标记是否发生截断。"""

    target = (_artifact_directory(run_id) / "changes.patch").resolve()
    if not target.is_file():
        raise HTTPException(status_code=404, detail="该运行尚未生成 Patch 产物")
    content = await asyncio.to_thread(target.read_text, encoding="utf-8")
    return {
        "patch": content[:max_chars],
        "truncated": len(content) > max_chars,
        "size_chars": len(content),
    }


def _scan_projects() -> list[ProjectItem]:
    """扫描项目目录；该函数由线程池调用，避免阻塞 ASGI 事件循环。"""

    root = get_settings().local_projects_root
    if not root.is_dir():
        return []
    items: list[ProjectItem] = []
    for directory in sorted(path for path in root.iterdir() if path.is_dir()):
        bug_doc = directory / "BUG.md"
        description = ""
        label = directory.name.replace("_", " ").strip().title()
        if bug_doc.is_file():
            text = bug_doc.read_text(encoding="utf-8", errors="replace")
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            if lines:
                label = lines[0].lstrip("# ").strip() or label
            if len(lines) > 1:
                description = lines[1][:240]
        items.append(
            ProjectItem(
                id=directory.name,
                label=label,
                relative_path=directory.name,
                description=description,
            )
        )
    return items


def _load_ui_definition() -> tuple[dict[str, Any], str]:
    """加载声明式 UI 定义并计算稳定版本。"""

    path = get_settings().resource_root / "workflow_ui.yaml"
    raw = path.read_bytes()
    payload = yaml.safe_load(raw)
    if not isinstance(payload, dict):
        raise RuntimeError("workflow_ui.yaml 顶层必须是对象")
    return payload, hashlib.sha256(raw).hexdigest()


def _read_model_config() -> ModelConfigResponse:
    """读取模型网关配置状态。"""

    public = _model_gateway_store().public()
    return ModelConfigResponse.model_validate(public.model_dump())


def _update_model_config(payload: ModelConfigUpdate) -> ModelConfigResponse:
    """写入模型网关配置。网关每次请求读取配置，保存后立即生效。"""

    try:
        _model_gateway_store().update(
            ModelGatewayConfigUpdate(
                provider=payload.provider,
                api_key=payload.api_key,
                base_url=payload.base_url,
                model=payload.model,
                anthropic_version=payload.anthropic_version,
            )
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _read_model_config()


def _model_gateway_store() -> ModelGatewayConfigStore:
    return ModelGatewayConfigStore(default_gateway_config_path())


async def _probe_service(
    client: httpx.AsyncClient,
    service_id: str,
    label: str,
    url: str,
    enabled: bool,
) -> ServiceHealth:
    """探测外部服务并将异常转换为可展示状态。"""

    if not enabled:
        return ServiceHealth(
            id=service_id,
            label=label,
            status="disabled",
            message="当前运行模式未启用",
        )
    loop = asyncio.get_running_loop()
    started = loop.time()
    try:
        response = await client.get(url)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        return ServiceHealth(
            id=service_id,
            label=label,
            status="unhealthy",
            latency_ms=round((loop.time() - started) * 1000),
            message=(str(exc).strip() or type(exc).__name__)[-500:],
        )
    return ServiceHealth(
        id=service_id,
        label=label,
        status="healthy",
        latency_ms=round((loop.time() - started) * 1000),
    )


def _artifact_directory(run_id: str) -> Path:
    """解析业务 Run 的产物目录并阻止路径逃逸。"""

    if not _RUN_ID_PATTERN.fullmatch(run_id):
        raise HTTPException(status_code=400, detail="Run ID 不合法")
    root = get_settings().artifact_root.resolve()
    target = (root / run_id).resolve()
    if not target.is_relative_to(root):
        raise HTTPException(status_code=400, detail="Run ID 不合法")
    return target


def _list_artifacts(directory: Path) -> list[ArtifactItem]:
    """列出目录内的一级文本产物。"""

    items: list[ArtifactItem] = []
    for path in sorted(directory.iterdir()):
        if not path.is_file() or not _ARTIFACT_ID_PATTERN.fullmatch(path.name):
            continue
        items.append(
            ArtifactItem(
                id=path.name,
                label=_artifact_label(path.name),
                content_type=(
                    "application/json" if path.suffix == ".json" else "text/plain"
                ),
                size_bytes=path.stat().st_size,
            )
        )
    return items


def _artifact_label(name: str) -> str:
    """为已知产物提供中文名称。"""

    return {
        "changes.patch": "代码 Patch",
        "summary.json": "运行摘要",
    }.get(name, name)
