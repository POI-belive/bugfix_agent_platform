"""应用层对外依赖端口。"""

from bugfix_platform.application.ports.agent_runtime import AgentRequest, AgentRuntime
from bugfix_platform.application.ports.artifacts import ArtifactStore
from bugfix_platform.application.ports.ci import CiProvider
from bugfix_platform.application.ports.repository import RepositoryProvider
from bugfix_platform.application.ports.source_control import SourceControlProvider
from bugfix_platform.application.ports.test_runner import TestRunner

__all__ = [
    "AgentRequest",
    "AgentRuntime",
    "ArtifactStore",
    "CiProvider",
    "RepositoryProvider",
    "SourceControlProvider",
    "TestRunner",
]
