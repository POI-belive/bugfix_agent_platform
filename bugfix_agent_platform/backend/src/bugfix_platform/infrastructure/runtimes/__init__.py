"""Agent Runtime 适配器。"""

from bugfix_platform.infrastructure.runtimes.fake import FakeAgentRuntime
from bugfix_platform.infrastructure.runtimes.hermes import HermesHttpRuntime

__all__ = ["FakeAgentRuntime", "HermesHttpRuntime"]

