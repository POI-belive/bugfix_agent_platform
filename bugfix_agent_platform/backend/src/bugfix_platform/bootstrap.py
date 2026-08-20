"""组装应用依赖，是基础设施实现进入工作流的唯一入口。"""

from __future__ import annotations

from dataclasses import dataclass
from threading import Lock

from bugfix_platform.agents.catalog import AgentCatalog
from bugfix_platform.application.ports.agent_runtime import AgentRuntime
from bugfix_platform.application.ports.artifacts import ArtifactStore
from bugfix_platform.application.ports.repository import RepositoryProvider
from bugfix_platform.application.ports.test_runner import TestRunner
from bugfix_platform.application.reliability import RetryPolicy
from bugfix_platform.application.services.agent_service import AgentService
from bugfix_platform.application.services.skill_observer import SkillObserver
from bugfix_platform.config import Settings, get_settings
from bugfix_platform.infrastructure.artifacts.local import LocalArtifactStore
from bugfix_platform.infrastructure.repositories.local_directory import (
    LocalDirectoryRepositoryProvider,
)
from bugfix_platform.infrastructure.runtimes.fake import FakeAgentRuntime
from bugfix_platform.infrastructure.runtimes.hermes import HermesHttpRuntime
from bugfix_platform.infrastructure.runtimes.retrying import RetryingAgentRuntime
from bugfix_platform.infrastructure.runtimes.routing import RoleRoutingAgentRuntime
from bugfix_platform.infrastructure.test_runners.fake import FakeTestRunner
from bugfix_platform.infrastructure.test_runners.retrying import RetryingTestRunner
from bugfix_platform.infrastructure.test_runners.sandbox_http import SandboxHttpTestRunner


@dataclass(frozen=True)
class ServiceContainer:
    """工作流节点所需服务集合。"""

    agent_service: AgentService
    repository: RepositoryProvider
    test_runner: TestRunner
    artifacts: ArtifactStore
    skill_observer: SkillObserver


_container: ServiceContainer | None = None
_container_lock = Lock()


def build_container(settings: Settings | None = None) -> ServiceContainer:
    """根据配置创建生产或测试 Adapter。"""

    current = settings or get_settings()
    retry_policy = RetryPolicy(
        max_attempts=current.retry_max_attempts,
        initial_delay_seconds=current.retry_initial_delay_seconds,
        max_delay_seconds=current.retry_max_delay_seconds,
        multiplier=current.retry_multiplier,
        jitter_ratio=current.retry_jitter_ratio,
    )
    runtime: AgentRuntime
    if current.agent_runtime == "hermes":
        hermes_api_key = current.hermes_api_key.get_secret_value()
        runtime = RoleRoutingAgentRuntime(
            read_only_runtime=HermesHttpRuntime(
                base_url=current.hermes_base_url,
                api_key=hermes_api_key,
                model=current.hermes_model,
                poll_interval_seconds=current.hermes_poll_interval_seconds,
            ),
            fixer_runtime=HermesHttpRuntime(
                base_url=current.hermes_fixer_base_url,
                api_key=hermes_api_key,
                model=current.hermes_model,
                poll_interval_seconds=current.hermes_poll_interval_seconds,
            ),
        )
    else:
        runtime = FakeAgentRuntime()
    runtime = RetryingAgentRuntime(
        runtime,
        default_policy=retry_policy,
    )

    test_runner: TestRunner
    if current.test_runner == "sandbox_http":
        test_runner = RetryingTestRunner(
            SandboxHttpTestRunner(
                base_url=current.sandbox_base_url,
                api_key=current.sandbox_api_key.get_secret_value(),
                image=current.sandbox_image,
            ),
            policy=retry_policy,
        )
    else:
        test_runner = FakeTestRunner()

    repository = LocalDirectoryRepositoryProvider(
        allowed_root=current.local_projects_root,
        workspace_root=current.workspace_root,
        agent_workspace_root=current.agent_workspace_root,
    )
    artifacts = LocalArtifactStore(current.artifact_root)
    skill_observer = SkillObserver(
        project_root=current.project_skill_root,
        generated_root=current.generated_skill_root,
    )
    catalog = AgentCatalog(current.resource_root)
    return ServiceContainer(
        agent_service=AgentService(catalog, runtime),
        repository=repository,
        test_runner=test_runner,
        artifacts=artifacts,
        skill_observer=skill_observer,
    )


def get_container() -> ServiceContainer:
    """延迟创建进程级依赖容器。"""

    global _container
    if _container is None:
        with _container_lock:
            if _container is None:
                _container = build_container()
    return _container


def set_container(container: ServiceContainer | None) -> None:
    """测试专用覆盖点；传入 None 可恢复默认延迟创建。"""

    global _container
    with _container_lock:
        _container = container
