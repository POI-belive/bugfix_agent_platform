"""应用层统一异常。"""


class CapabilityNotSupportedError(RuntimeError):
    """当前 Adapter 尚未实现目标架构能力。"""


class ExternalServiceError(RuntimeError):
    """Hermes、模型网关、Sandbox 等外部服务的统一异常。"""

    def __init__(self, code: str, message: str, *, service: str) -> None:
        self.code = code
        self.service = service
        self.message = message
        super().__init__(f"[{service}:{code}] {message}")


class RetryableExternalServiceError(ExternalServiceError):
    """明确允许平台按幂等策略重试的暂时性外部错误。"""


class RetryExhaustedError(ExternalServiceError):
    """暂时性错误达到统一重试上限。"""

    def __init__(
        self,
        *,
        service: str,
        attempts: int,
        last_error: Exception,
    ) -> None:
        self.attempts = attempts
        self.last_error = last_error
        super().__init__(
            "RETRY_EXHAUSTED",
            f"连续 {attempts} 次执行仍失败；最后错误：{last_error}",
            service=service,
        )


class HumanInputValidationError(ValueError):
    """人工输入不符合工作流约定时抛出的结构化异常。

    该异常既保留适合日志检索的错误码，也提供可直接展示给用户的中文提示。
    工作流节点可以捕获它并创建新的 Interrupt，避免一次误输入让整个 Run 失败。
    """

    def __init__(
        self,
        code: str,
        message: str,
        *,
        received_type: str,
        examples: tuple[str, ...],
    ) -> None:
        self.code = code
        self.message = message
        self.received_type = received_type
        self.examples = examples
        example_text = "；正确示例：" + " 或 ".join(examples)
        super().__init__(
            f"[{code}] {message}；收到的数据类型：{received_type}{example_text}"
        )

    def as_payload(self) -> dict[str, object]:
        """转换为可以安全写入 LangGraph Interrupt 的错误信息。"""

        return {
            "code": self.code,
            "message": self.message,
            "received_type": self.received_type,
            "examples": list(self.examples),
        }
