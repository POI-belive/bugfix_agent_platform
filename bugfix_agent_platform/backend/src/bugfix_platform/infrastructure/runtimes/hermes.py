"""通过 Hermes Runs API 执行真实专业 Agent。"""

from __future__ import annotations

import asyncio
import json
from typing import Any, ClassVar, cast

import httpx
from json_repair import repair_json
from jsonschema import ValidationError, validate

from bugfix_platform.application.errors import (
    ExternalServiceError,
    RetryableExternalServiceError,
)
from bugfix_platform.application.ports.agent_runtime import (
    AgentRequest,
    ProgressCallback,
)
from bugfix_platform.domain.models import AgentResult, AgentStatus


class HermesRuntimeError(RuntimeError):
    """Hermes 连接、执行或输出错误。"""


class HermesHttpRuntime:
    """使用 Runs API，支持长任务轮询、取消和进度事件。"""

    TERMINAL_STATUSES: ClassVar[frozenset[str]] = frozenset(
        {"completed", "failed", "cancelled"}
    )

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        poll_interval_seconds: float = 2,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._poll_interval = poll_interval_seconds
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            base_url=self._base_url,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=httpx.Timeout(30, read=30),
        )

    async def execute(
        self,
        request: AgentRequest,
        on_progress: ProgressCallback | None = None,
    ) -> AgentResult:
        """提交 Hermes Run，轮询到终态并校验结构化输出。"""

        payload = {
            "input": request.task,
            "session_id": f"{request.run_id}:{request.node_id}",
            "instructions": request.instructions,
        }
        runtime_attempt = request.metadata.get("runtime_attempt")
        attempt_suffix = (
            f":attempt:{runtime_attempt}"
            if isinstance(runtime_attempt, int) and runtime_attempt > 1
            else ""
        )
        headers = {
            "Idempotency-Key": (
                f"{request.run_id}:{request.node_id}{attempt_suffix}"
            ),
            "X-Hermes-Session-Key": (
                f"bugfix:{request.run_id}:{request.node_id}"
            ),
        }
        response = await self._request(
            "POST",
            "/v1/runs",
            json=payload,
            headers=headers,
        )
        remote_run_id = str(response.json()["run_id"])
        await self._emit(
            on_progress,
            {
                "event": "hermes_run_started",
                "agent_id": request.metadata["agent_id"],
                "remote_run_id": remote_run_id,
            },
        )

        try:
            async with asyncio.timeout(request.timeout_seconds):
                terminal = await self._poll_until_terminal(
                    remote_run_id,
                    request,
                    on_progress,
                )
        except TimeoutError as exc:
            event_diagnostics = await self._fetch_run_events(remote_run_id)
            await self._stop(remote_run_id)
            message = self._join_diagnostics(
                f"Hermes Run 超过 {request.timeout_seconds:g} 秒仍未完成",
                f"remote_run_id={remote_run_id}",
                f"model={self._model}",
                event_diagnostics,
            )
            raise RetryableExternalServiceError(
                "HERMES_RUN_TIMEOUT",
                message,
                service="hermes",
            ) from exc
        except asyncio.CancelledError:
            await self._stop(remote_run_id)
            raise

        status = str(terminal.get("status"))
        if status != "completed":
            event_diagnostics = await self._fetch_run_events(remote_run_id)
            error_message = self._join_diagnostics(
                self._terminal_error_message(terminal, status),
                event_diagnostics,
            )
            if event_diagnostics:
                await self._emit(
                    on_progress,
                    {
                        "event": "hermes_failure_diagnostics",
                        "agent_id": request.metadata["agent_id"],
                        "remote_run_id": remote_run_id,
                        "diagnostics": event_diagnostics,
                    },
                )
            if status == "failed" and self._is_transient_message(error_message):
                raise RetryableExternalServiceError(
                    "HERMES_TRANSIENT_RUN_FAILURE",
                    error_message,
                    service="hermes",
                )
            return AgentResult(
                status=(
                    AgentStatus.CANCELLED if status == "cancelled" else AgentStatus.FAILED
                ),
                runtime="hermes",
                provider="deepseek",
                model=str(terminal.get("model", self._model)),
                remote_run_id=remote_run_id,
                raw_output=str(terminal.get("output", "")),
                error_code=f"hermes_{status}",
                error_message=error_message,
            )

        raw_output = str(terminal.get("output", ""))
        try:
            structured_output, relaxed = self._parse_or_coerce_output(
                raw_output,
                request,
            )
        except (json.JSONDecodeError, ValidationError, ValueError) as exc:
            raise HermesRuntimeError(
                f"Hermes 输出不符合 {request.metadata['agent_id']} Schema：{exc}"
            ) from exc

        if relaxed:
            await self._emit(
                on_progress,
                {
                    "event": "hermes_output_relaxed",
                    "agent_id": request.metadata["agent_id"],
                    "remote_run_id": remote_run_id,
                    "reason": "模型最终输出不是严格 JSON，平台已按 Schema 做宽松整理",
                },
            )
        await self._emit(
            on_progress,
            {
                "event": "hermes_run_completed",
                "agent_id": request.metadata["agent_id"],
                "remote_run_id": remote_run_id,
            },
        )
        return AgentResult(
            status=AgentStatus.SUCCEEDED,
            structured_output=structured_output,
            raw_output=raw_output,
            runtime="hermes",
            provider="deepseek",
            model=str(terminal.get("model", self._model)),
            remote_run_id=remote_run_id,
            usage=terminal.get("usage") or {},
        )

    async def health(self) -> dict[str, Any]:
        """读取 Hermes 详细健康状态。"""

        response = await self._request("GET", "/health/detailed")
        return cast(dict[str, Any], response.json())

    async def aclose(self) -> None:
        """只关闭由当前 Adapter 创建的客户端。"""

        if self._owns_client:
            await self._client.aclose()

    async def _poll_until_terminal(
        self,
        remote_run_id: str,
        request: AgentRequest,
        on_progress: ProgressCallback | None,
    ) -> dict[str, Any]:
        last_status: str | None = None
        while True:
            response = await self._request("GET", f"/v1/runs/{remote_run_id}")
            current = cast(dict[str, Any], response.json())
            status = str(current.get("status"))
            if status != last_status:
                await self._emit(
                    on_progress,
                    {
                        "event": "hermes_status_changed",
                        "agent_id": request.metadata["agent_id"],
                        "remote_run_id": remote_run_id,
                        "status": status,
                    },
                )
                last_status = status
            if status in self.TERMINAL_STATUSES:
                return current
            await asyncio.sleep(self._poll_interval)

    async def _stop(self, remote_run_id: str) -> None:
        try:
            await self._client.post(f"/v1/runs/{remote_run_id}/stop")
        except httpx.HTTPError:
            # 原始超时或取消更重要；停止失败由 Hermes 健康监控继续暴露。
            return

    async def _request(
        self,
        method: str,
        path: str,
        **kwargs: Any,
    ) -> httpx.Response:
        """把 HTTP 错误映射为平台统一的永久或暂时性异常。"""

        try:
            response = await self._client.request(method, path, **kwargs)
        except (
            httpx.ConnectError,
            httpx.ConnectTimeout,
            httpx.ReadError,
            httpx.ReadTimeout,
            httpx.RemoteProtocolError,
        ) as exc:
            raise RetryableExternalServiceError(
                "HERMES_NETWORK_ERROR",
                str(exc),
                service="hermes",
            ) from exc

        if response.status_code == 429 or response.status_code >= 500:
            raise RetryableExternalServiceError(
                f"HERMES_HTTP_{response.status_code}",
                self._response_error(response),
                service="hermes",
            )
        if response.is_error:
            raise ExternalServiceError(
                f"HERMES_HTTP_{response.status_code}",
                self._response_error(response),
                service="hermes",
            )
        return response

    async def _fetch_run_events(self, remote_run_id: str) -> str:
        """失败后补查 Hermes 事件流，尽量拿到工具或模型网关真实错误。

        `/v1/runs/{id}` 有时只返回顶层 `HTTP 500`，更具体的模型错误可能
        出现在 events endpoint。该补查只用于诊断，失败时不能覆盖原始 Run
        失败原因。
        """

        try:
            response = await self._client.get(f"/v1/runs/{remote_run_id}/events")
        except httpx.HTTPError:
            return ""
        if response.is_error:
            return ""
        body = response.text.strip()
        if not body:
            return ""
        content_type = response.headers.get("content-type", "").lower()
        if "application/json" in content_type:
            try:
                return self._format_events_payload(response.json())
            except json.JSONDecodeError:
                return body[-4000:]
        return self._format_events_text(body)

    @staticmethod
    def _response_error(response: httpx.Response) -> str:
        """提取 Hermes HTTP 错误正文，并限制长度避免污染 Trace。"""

        body = response.text.strip()
        if not body:
            return response.reason_phrase
        try:
            payload = response.json()
        except json.JSONDecodeError:
            return body[-4000:]
        formatted = HermesHttpRuntime._format_diagnostic_value(payload)
        return formatted[-4000:] if formatted else response.reason_phrase

    @staticmethod
    def _terminal_error_message(terminal: dict[str, Any], status: str) -> str:
        """从 Hermes 终态 Run 中提取尽可能完整的失败诊断。

        Hermes 不同版本返回的失败字段不完全一致，有时只把错误放在
        `output`、`detail` 或嵌套的 `raw_response` 中。这里统一收集这些
        字段，便于 LangGraph 日志直接看到模型网关或上游模型的真实原因。
        """

        parts: list[str] = []
        for key in (
            "error",
            "message",
            "detail",
            "output",
            "raw_response",
            "response",
            "last_error",
            "exception",
        ):
            if key not in terminal:
                continue
            formatted = HermesHttpRuntime._format_diagnostic_value(terminal[key])
            if formatted and formatted not in parts:
                parts.append(formatted)
        if not parts:
            parts.append(f"Hermes Run 状态为 {status}")
        return "；".join(parts)[-4000:]

    @staticmethod
    def _join_diagnostics(*items: str) -> str:
        """拼接去重后的诊断片段。"""

        parts: list[str] = []
        for item in items:
            stripped = item.strip()
            if stripped and stripped not in parts:
                parts.append(stripped)
        return "；".join(parts)[-6000:]

    @classmethod
    def _format_events_payload(cls, payload: Any) -> str:
        """从 Hermes events JSON 中提取最后若干条有价值事件。"""

        if isinstance(payload, dict):
            for key in ("events", "data", "items"):
                value = payload.get(key)
                if isinstance(value, list):
                    return cls._format_events_payload(value)
            return cls._format_diagnostic_value(payload)[-4000:]
        if isinstance(payload, list):
            tail = payload[-8:]
            formatted = [
                cls._format_diagnostic_value(item)
                for item in tail
                if item is not None
            ]
            return "Hermes events=" + " | ".join(formatted)[-4000:]
        return cls._format_diagnostic_value(payload)[-4000:]

    @staticmethod
    def _format_events_text(body: str) -> str:
        """兼容 SSE 或纯文本 events 响应。"""

        lines = [line.strip() for line in body.splitlines() if line.strip()]
        return ("Hermes events=" + " | ".join(lines[-20:]))[-4000:]

    @staticmethod
    def _format_diagnostic_value(value: Any) -> str:
        """把诊断字段转成可读文本，保留 JSON 结构但不展开过长内容。"""

        if value is None:
            return ""
        if isinstance(value, str):
            return value.strip()
        try:
            return json.dumps(value, ensure_ascii=False, default=str)
        except TypeError:
            return str(value)

    @staticmethod
    def _is_transient_message(message: str) -> bool:
        """识别 Hermes 已进入终态但明显来自上游暂时故障的错误。"""

        lowered = message.lower()
        if any(
            marker in lowered
            for marker in (
                "insufficient balancer",
                "insufficient balance",
                "payment required",
                "billing",
                "quota exceeded",
                "invalid api key",
                "incorrect api key",
                "authentication",
                "unauthorized",
                "forbidden",
                "permission denied",
                "upstream_status_code\": 401",
                "upstream_status_code\": 402",
                "upstream_status_code\": 403",
            )
        ):
            return False
        return any(
            marker in lowered
            for marker in (
                "rate limit",
                "too many requests",
                "timeout",
                "timed out",
                "temporarily unavailable",
                "upstream",
                "empty stream",
                "connection reset",
            )
        )

    @staticmethod
    async def _emit(
        callback: ProgressCallback | None,
        event: dict[str, Any],
    ) -> None:
        if callback is not None:
            await callback(event)

    @staticmethod
    def _parse_json(raw_output: str) -> dict[str, Any]:
        """从模型输出中提取 JSON 对象。

        即使提示词要求只返回 JSON，真实模型仍可能在 JSON 前后附加解释文字，
        或使用 Markdown 代码围栏。这里使用标准库解码器从每个左花括号开始
        尝试解析首个完整对象，同时保持后续 JSON Schema 校验为最终边界。
        """

        cleaned = raw_output.strip()
        if not cleaned:
            raise ValueError("Hermes 输出为空")

        decoder = json.JSONDecoder()
        last_error: json.JSONDecodeError | None = None
        for start, character in enumerate(cleaned):
            if character != "{":
                continue
            try:
                value, _ = decoder.raw_decode(cleaned, start)
            except json.JSONDecodeError as exc:
                last_error = exc
                continue
            if isinstance(value, dict):
                return cast(dict[str, Any], value)

        # 标准 JSON 解析失败后，再修复 LLM 常见的未转义引号、漏逗号等问题。
        # 修复只解决语法问题；字段、类型和额外属性仍由调用方的 JSON Schema
        # 严格校验，不能因“修复成功”绕过输出契约。
        repaired = repair_json(cleaned, return_objects=True)
        if isinstance(repaired, dict):
            return repaired

        if last_error is not None:
            raise last_error
        raise ValueError("Hermes 输出中未找到 JSON 对象")

    @classmethod
    def _parse_or_coerce_output(
        cls,
        raw_output: str,
        request: AgentRequest,
    ) -> tuple[dict[str, Any], bool]:
        """解析 Hermes 输出；必要时降级整理成当前 Agent 的 Schema。

        Hermes 是 agentic runtime，真实执行时可能把工具失败、总结文字或
        Markdown 混入最终回答。主流程更关心“工作区是否真的被修好”，因此
        对输出格式适度宽松：能提取 JSON 就严格校验；不能提取或字段轻微
        不合规时，整理成 Schema 允许的最小对象，让沙箱测试和质量门禁继续
        承担最终判断。
        """

        try:
            parsed = cls._parse_json(raw_output)
            structured = cls._coerce_to_schema(
                parsed,
                request.output_schema,
                fallback_text=raw_output,
            )
            validate(structured, request.output_schema)
            return structured, structured != parsed
        except (json.JSONDecodeError, ValidationError, ValueError) as exc:
            fallback = cls._agent_fallback_output(
                raw_output,
                request,
                reason=str(exc),
            )
            validate(fallback, request.output_schema)
            return fallback, True

    @classmethod
    def _agent_fallback_output(
        cls,
        raw_output: str,
        request: AgentRequest,
        *,
        reason: str,
    ) -> dict[str, Any]:
        """为已知 Agent 生成可继续流转的最小结构化结果。"""

        agent_id = str(request.metadata.get("agent_id", "unknown"))
        context = request.metadata.get("context")
        variables = context if isinstance(context, dict) else {}
        text = cls._compact_text(raw_output) or f"Hermes 输出格式不合规：{reason}"

        if agent_id == "triage":
            bug = variables.get("bug")
            normalized_bug = json.dumps(bug, ensure_ascii=False) if bug else text
            return {
                "ready": True,
                "risk_level": "medium",
                "normalized_bug": normalized_bug,
                "missing_information": [],
                "reasoning": f"平台宽松整理 Hermes 输出：{text}",
            }
        if agent_id == "supervisor":
            return {
                "strategy": f"平台宽松整理 Hermes 输出：{text}",
                "tasks": [
                    {
                        "id": "investigate-main",
                        "focus": "代码与测试",
                        "question": text,
                    }
                ],
            }
        if agent_id == "investigator":
            task = variables.get("investigation_task")
            task_id = (
                str(task.get("id"))
                if isinstance(task, dict) and task.get("id")
                else "investigate-main"
            )
            return {
                "task_id": task_id,
                "findings": [text],
                "evidence": [],
                "root_cause_hypothesis": text,
            }
        if agent_id == "repair_supervisor":
            return {
                "strategy": f"平台宽松整理 Hermes 输出：{text}",
                "code_tasks": [
                    {
                        "id": "code-fix-main",
                        "objective": text,
                        "target_files": [],
                        "constraints": ["保持最小修改，禁止无关重构"],
                    }
                ],
                "test_tasks": [
                    {
                        "id": "test-regression-main",
                        "objective": "补充或调整能够覆盖该 Bug 的回归测试",
                        "scenarios": [text],
                        "target_files": [],
                    }
                ],
                "acceptance_criteria": ["沙箱测试通过，且质量门禁无阻断项"],
                "forbidden_changes": ["无关重构", "删除测试", "弱化断言"],
            }
        if agent_id in {"fixer", "test_engineer"}:
            return {
                "summary": f"平台宽松整理 Hermes 输出：{text}",
                "changed_files": [],
                "tests_suggested": [],
            }
        if agent_id in {"reviewer", "test_reviewer"}:
            return {
                "approved": False,
                "summary": f"平台宽松整理 Hermes 输出：{text}",
                "findings": [text],
            }
        coerced = cls._coerce_to_schema(
            {},
            request.output_schema,
            fallback_text=text,
        )
        # AgentRuntime 契约要求顶层始终是对象；Schema 缺失或异常时也不泄漏任意类型。
        return coerced if isinstance(coerced, dict) else {}

    @classmethod
    def _coerce_to_schema(
        cls,
        value: Any,
        schema: dict[str, Any],
        *,
        fallback_text: str,
    ) -> Any:
        """把轻微不合规的 JSON 整理到 Schema 形状内。"""

        expected_type = schema.get("type")
        if "enum" in schema:
            choices = schema["enum"]
            if isinstance(choices, list) and value in choices:
                return value
            return choices[0] if choices else value

        if expected_type == "object":
            source = value if isinstance(value, dict) else {}
            properties = schema.get("properties")
            props = properties if isinstance(properties, dict) else {}
            required = schema.get("required")
            required_fields = required if isinstance(required, list) else []
            result: dict[str, Any] = {}
            for key, child_schema in props.items():
                if key in source:
                    result[key] = cls._coerce_to_schema(
                        source[key],
                        child_schema,
                        fallback_text=fallback_text,
                    )
                elif key in required_fields:
                    result[key] = cls._default_for_schema(
                        child_schema,
                        fallback_text=fallback_text,
                    )
            return result

        if expected_type == "array":
            item_schema = schema.get("items")
            items = item_schema if isinstance(item_schema, dict) else {}
            source_items = value if isinstance(value, list) else []
            coerced = [
                cls._coerce_to_schema(item, items, fallback_text=fallback_text)
                for item in source_items
            ]
            min_items = int(schema.get("minItems", 0))
            while len(coerced) < min_items:
                coerced.append(
                    cls._default_for_schema(items, fallback_text=fallback_text)
                )
            max_items = schema.get("maxItems")
            if isinstance(max_items, int):
                coerced = coerced[:max_items]
            return coerced

        if expected_type == "boolean":
            if isinstance(value, bool):
                return value
            if isinstance(value, str):
                lowered = value.strip().lower()
                if lowered in {"true", "yes", "y", "1", "是", "通过"}:
                    return True
                if lowered in {"false", "no", "n", "0", "否", "不通过"}:
                    return False
            return bool(value)

        if expected_type == "string":
            if value is None:
                return cls._compact_text(fallback_text)
            return cls._compact_text(str(value))

        if expected_type == "integer":
            try:
                return int(value)
            except (TypeError, ValueError):
                return 0

        if expected_type == "number":
            try:
                return float(value)
            except (TypeError, ValueError):
                return 0.0

        return value

    @classmethod
    def _default_for_schema(
        cls,
        schema: dict[str, Any],
        *,
        fallback_text: str,
    ) -> Any:
        expected_type = schema.get("type")
        if "enum" in schema and isinstance(schema["enum"], list) and schema["enum"]:
            return schema["enum"][0]
        if expected_type == "object":
            return cls._coerce_to_schema({}, schema, fallback_text=fallback_text)
        if expected_type == "array":
            min_items = int(schema.get("minItems", 0))
            item_schema = schema.get("items")
            items = item_schema if isinstance(item_schema, dict) else {}
            return [
                cls._default_for_schema(items, fallback_text=fallback_text)
                for _ in range(min_items)
            ]
        if expected_type == "boolean":
            return False
        if expected_type in {"integer", "number"}:
            return 0
        return cls._compact_text(fallback_text)

    @staticmethod
    def _compact_text(text: str, *, limit: int = 1200) -> str:
        compacted = " ".join(str(text).strip().split())
        if not compacted:
            return "Hermes 未返回可解析的结构化内容"
        return compacted[-limit:]
