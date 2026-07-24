"""测试执行适配器。"""

from bugfix_platform.infrastructure.test_runners.fake import FakeTestRunner
from bugfix_platform.infrastructure.test_runners.sandbox_http import SandboxHttpTestRunner

__all__ = ["FakeTestRunner", "SandboxHttpTestRunner"]

