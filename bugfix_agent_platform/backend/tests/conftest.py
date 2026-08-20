"""测试公共夹具。"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from bugfix_platform.agents.catalog import AgentCatalog
from bugfix_platform.application.services.agent_service import AgentService
from bugfix_platform.application.services.skill_observer import SkillObserver
from bugfix_platform.bootstrap import ServiceContainer, set_container
from bugfix_platform.config import get_settings
from bugfix_platform.infrastructure.artifacts.local import LocalArtifactStore
from bugfix_platform.infrastructure.repositories.local_directory import (
    LocalDirectoryRepositoryProvider,
)
from bugfix_platform.infrastructure.runtimes.fake import FakeAgentRuntime, FakeResponder
from bugfix_platform.infrastructure.test_runners.fake import FakeTestRunner


@pytest.fixture
def sample_root() -> Path:
    """返回受版本控制的 Python 样例根目录。"""

    return Path(__file__).resolve().parents[1] / "sample_projects" / "python"


@pytest.fixture
def install_container(tmp_path: Path, sample_root: Path):
    """返回一个工厂，可为每个测试注入 Runtime 和测试结果。"""

    def factory(
        *,
        responders: dict[str, FakeResponder] | None = None,
        test_outcomes: list[bool] | None = None,
    ) -> ServiceContainer:
        repository = LocalDirectoryRepositoryProvider(
            allowed_root=sample_root,
            workspace_root=tmp_path / "workspaces",
            agent_workspace_root=Path("/workspace-data"),
        )
        runtime = FakeAgentRuntime(responders)
        container = ServiceContainer(
            agent_service=AgentService(
                AgentCatalog(get_settings().resource_root),
                runtime,
            ),
            repository=repository,
            test_runner=FakeTestRunner(test_outcomes),
            artifacts=LocalArtifactStore(tmp_path / "artifacts"),
            skill_observer=SkillObserver(
                project_root=Path(__file__).resolve().parents[1] / "skills" / "project",
                generated_root=tmp_path / "hermes-generated-skills",
            ),
        )
        set_container(container)
        return container

    yield factory
    set_container(None)


@pytest.fixture(autouse=True)
def reset_container() -> Iterator[None]:
    """避免全局依赖容器在测试之间泄漏。"""

    set_container(None)
    yield
    set_container(None)
