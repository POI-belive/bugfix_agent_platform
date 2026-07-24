"""只接受参数数组和白名单镜像的 Docker 测试执行服务。"""

from __future__ import annotations

import asyncio
import hmac
import os
import time
from contextlib import suppress
from pathlib import Path, PurePosixPath

import docker
from docker.errors import DockerException
from fastapi import Depends, FastAPI, Header, HTTPException, status
from pydantic import BaseModel, Field, field_validator

from bugfix_platform.domain.models import TestReport

app = FastAPI(title="BugFix Sandbox Runner", version="0.1.0")


class SandboxRequest(BaseModel):
    """一次受限测试执行请求。"""

    workspace_relative: str = Field(min_length=1, max_length=500)
    command: list[str] = Field(min_length=1, max_length=32)
    timeout_seconds: float = Field(default=600, gt=0, le=1800)
    image: str = Field(min_length=1, max_length=200)
    network_enabled: bool = False

    @field_validator("workspace_relative")
    @classmethod
    def validate_relative_path(cls, value: str) -> str:
        """禁止绝对路径、父目录和平台分隔符绕过。"""

        path = PurePosixPath(value)
        if path.is_absolute() or ".." in path.parts or "\\" in value:
            raise ValueError("workspace_relative 必须是安全的 POSIX 相对路径")
        return value

    @field_validator("command")
    @classmethod
    def validate_command(cls, value: list[str]) -> list[str]:
        """只接受 argv 数组，拒绝空参数和控制字符。"""

        if any(not part or "\x00" in part or len(part) > 1000 for part in value):
            raise ValueError("测试命令包含空参数、NUL 或超长参数")
        return value


def _expected_key() -> str:
    key = os.getenv("SANDBOX_API_KEY", "")
    if len(key) < 8:
        raise RuntimeError("SANDBOX_API_KEY 至少需要 8 个字符")
    return key


def _authenticate(authorization: str = Header(default="")) -> None:
    """使用常量时间比较校验内部 Bearer Token。"""

    prefix = "Bearer "
    supplied = authorization[len(prefix) :] if authorization.startswith(prefix) else ""
    if not hmac.compare_digest(supplied, _expected_key()):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="认证失败")


@app.get("/health")
def health() -> dict[str, str]:
    """检查 Runner 进程与 Docker Daemon 是否可用。"""

    try:
        docker.from_env().ping()
    except DockerException as exc:
        raise HTTPException(status_code=503, detail=f"Docker 不可用：{exc}") from exc
    return {"status": "ok"}


@app.post(
    "/v1/tests/run",
    response_model=TestReport,
    dependencies=[Depends(_authenticate)],
)
async def run_tests(request: SandboxRequest) -> TestReport:
    """在线程中执行阻塞 Docker SDK 调用，避免卡住 FastAPI 事件循环。"""

    return await asyncio.to_thread(_run_container, request)


def _run_container(request: SandboxRequest) -> TestReport:
    """创建一次性最小权限容器并收集退出码和日志。"""

    allowed_images = {
        item.strip()
        for item in os.getenv(
            "SANDBOX_ALLOWED_IMAGES",
            "bugfix-python-test:0.1.0",
        ).split(",")
        if item.strip()
    }
    if request.image not in allowed_images:
        raise HTTPException(status_code=400, detail=f"镜像不在白名单：{request.image}")
    if request.network_enabled:
        raise HTTPException(status_code=400, detail="第一阶段禁止测试容器访问网络")

    host_root = Path(os.environ["SANDBOX_HOST_WORKSPACE_ROOT"])
    workspace = host_root / request.workspace_relative
    # resolve(strict=False) 用于路径边界检查；实际存在性由 Docker Daemon 再校验。
    resolved = workspace.resolve(strict=False)
    if not resolved.is_relative_to(host_root.resolve(strict=False)):
        raise HTTPException(status_code=400, detail="工作区路径越界")

    client = docker.from_env()
    container = None
    started = time.monotonic()
    try:
        container = client.containers.create(
            image=request.image,
            command=request.command,
            working_dir="/workspace",
            detach=True,
            network_disabled=True,
            read_only=True,
            cap_drop=["ALL"],
            security_opt=["no-new-privileges:true"],
            mem_limit=os.getenv("SANDBOX_MEMORY_LIMIT", "1g"),
            nano_cpus=int(float(os.getenv("SANDBOX_CPU_LIMIT", "1.0")) * 1_000_000_000),
            pids_limit=int(os.getenv("SANDBOX_PIDS_LIMIT", "256")),
            user=os.getenv("SANDBOX_USER", "65534:65534"),
            environment={
                "PYTHONDONTWRITEBYTECODE": "1",
                "PYTHONUNBUFFERED": "1",
                "HOME": "/tmp",
            },
            tmpfs={"/tmp": "rw,noexec,nosuid,size=128m"},
            volumes={str(resolved): {"bind": "/workspace", "mode": "rw"}},
            labels={"managed-by": "bugfix-sandbox-runner"},
        )
        container.start()
        timed_out = False
        try:
            result = container.wait(timeout=request.timeout_seconds)
            exit_code = int(result["StatusCode"])
        except Exception as exc:
            # docker-py 会把 wait 超时包装为 requests/urllib3 异常；统一转为超时报告。
            timed_out = True
            exit_code = 124
            container.kill()
            container.wait(timeout=30)
            timeout_message = f"测试执行超过 {request.timeout_seconds} 秒：{exc}"
        logs = container.logs(stdout=True, stderr=True).decode("utf-8", errors="replace")
        max_log_bytes = int(os.getenv("SANDBOX_MAX_LOG_BYTES", "1000000"))
        if len(logs.encode("utf-8")) > max_log_bytes:
            logs = logs[-max_log_bytes:] + "\n[日志已截断]"
        return TestReport(
            passed=exit_code == 0 and not timed_out,
            command=request.command,
            exit_code=exit_code,
            stdout=logs if not timed_out else "",
            stderr=timeout_message if timed_out else "",
            duration_seconds=time.monotonic() - started,
            timed_out=timed_out,
        )
    except DockerException as exc:
        raise HTTPException(status_code=502, detail=f"创建测试容器失败：{exc}") from exc
    finally:
        if container is not None:
            # 清理失败会由基于 label 的运维任务继续处理，不覆盖测试主结果。
            with suppress(DockerException):
                container.remove(force=True)
