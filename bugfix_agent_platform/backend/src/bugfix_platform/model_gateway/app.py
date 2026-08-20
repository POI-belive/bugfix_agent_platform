"""OpenAI/DeepSeek 兼容的内部模型网关。"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

from bugfix_platform.model_gateway.config import (
    ModelGatewayConfig,
    ModelGatewayConfigStore,
    default_gateway_config_path,
)

app = FastAPI(
    title="BugFix Model Gateway",
    version="0.1.0",
    docs_url=None,
    redoc_url=None,
)

_HOP_BY_HOP_HEADERS = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
}

_MAX_UPSTREAM_ERROR_BODY_CHARS = 4000
_MAX_DIAGNOSTIC_VALUE_CHARS = 8000


@app.middleware("http")
async def diagnostics_middleware(request: Request, call_next: Any) -> Response:
    """记录网关自身未捕获异常，避免 Hermes 只暴露裸 500。

    诊断日志写入模型网关配置目录，该目录在 Docker Compose 中已挂载到宿主机。
    日志只包含 provider/model/path/status/body 摘要，不记录 Authorization 或 API Key。
    """

    try:
        return await call_next(request)
    except Exception as exc:
        await _append_gateway_diagnostic(
            {
                "event": "gateway_unhandled_exception",
                "method": request.method,
                "path": request.url.path,
                "exception_type": type(exc).__name__,
                "message": str(exc),
            }
        )
        raise


@app.get("/health")
def health() -> dict[str, Any]:
    """返回网关自身健康状态和配置是否完整。"""

    config = _store().read()
    return {
        "status": "ok" if config.api_key_configured else "degraded",
        "provider": config.provider,
        "model": config.model,
        "api_key_configured": config.api_key_configured,
    }


@app.api_route(
    "/{path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
)
async def proxy(path: str, request: Request) -> Response:
    """把 Hermes 的模型请求转发到当前配置的上游模型服务。"""

    if path in {"health", ""}:
        return JSONResponse(health())
    config = _store().read()
    if not config.api_key_configured:
        await _append_gateway_diagnostic(
            {
                "event": "gateway_config_error",
                "provider": config.provider,
                "configured_model": config.model,
                "path": path,
                "message": f"模型网关未配置 {config.provider} API Key",
            }
        )
        raise HTTPException(status_code=400, detail=f"模型网关未配置 {config.provider} API Key")

    probe_response = _model_probe_response(path, config)
    if probe_response is not None:
        return probe_response

    body = await request.body()
    if config.provider == "anthropic" and _is_openai_chat_path(path):
        return await _proxy_anthropic_chat(request, body, config)

    if request.method.upper() == "POST" and _looks_like_json(request):
        body = _override_model(body, config)

    upstream_url = _join_url(config.base_url, path)
    headers = _forward_headers(request, config)
    client = httpx.AsyncClient(timeout=httpx.Timeout(60, read=None))
    started_at = time.time()
    try:
        upstream_request = client.build_request(
            request.method,
            upstream_url,
            params=request.query_params,
            headers=headers,
            content=body,
        )
        upstream_response = await client.send(upstream_request, stream=True)
    except httpx.HTTPError as exc:
        await client.aclose()
        await _append_gateway_diagnostic(
            {
                "event": "upstream_connection_error",
                "provider": config.provider,
                "configured_model": config.model,
                "path": path,
                "upstream_url": upstream_url,
                "exception_type": type(exc).__name__,
                "message": str(exc),
            }
        )
        raise HTTPException(status_code=502, detail=f"上游模型服务不可用：{exc}") from exc

    response_headers = _response_headers(upstream_response)
    if _should_trace_request(path):
        await _append_gateway_diagnostic(
            {
                "event": "upstream_response_started",
                "provider": config.provider,
                "configured_model": config.model,
                "path": path,
                "upstream_status_code": upstream_response.status_code,
                "duration_seconds": round(time.time() - started_at, 3),
            }
        )
    if upstream_response.is_error:
        content = await upstream_response.aread()
        await upstream_response.aclose()
        await client.aclose()
        await _append_gateway_diagnostic(
            {
                "event": "upstream_model_error",
                **_gateway_error_payload(
                    upstream_response,
                    content,
                    config=config,
                    path=path,
                )["error"],
            }
        )
        return _gateway_error_response(
            upstream_response,
            content,
            config=config,
            path=path,
        )
    if _is_stream_response(upstream_response):
        return StreamingResponse(
            _stream_and_close(
                upstream_response,
                client,
                trace={
                    "provider": config.provider,
                    "configured_model": config.model,
                    "path": path,
                    "started_at": started_at,
                }
                if _should_trace_request(path)
                else None,
            ),
            status_code=upstream_response.status_code,
            headers=response_headers,
            media_type=upstream_response.headers.get("content-type"),
        )
    content = await upstream_response.aread()
    await upstream_response.aclose()
    await client.aclose()
    if _should_trace_request(path):
        await _append_gateway_diagnostic(
            {
                "event": "upstream_response_completed",
                "provider": config.provider,
                "configured_model": config.model,
                "path": path,
                "upstream_status_code": upstream_response.status_code,
                "duration_seconds": round(time.time() - started_at, 3),
                "response_bytes": len(content),
            }
        )
    return Response(
        content=content,
        status_code=upstream_response.status_code,
        headers=response_headers,
        media_type=upstream_response.headers.get("content-type"),
    )


def _store() -> ModelGatewayConfigStore:
    return ModelGatewayConfigStore(default_gateway_config_path())


def _looks_like_json(request: Request) -> bool:
    return "application/json" in request.headers.get("content-type", "")


def _model_probe_response(path: str, config: ModelGatewayConfig) -> JSONResponse | None:
    """本地响应 Hermes 的模型能力探测接口，避免把非标准路径转发给 DeepSeek。

    Hermes 会尝试兼容多种本地模型服务协议，例如 Ollama 的 `/api/tags`、
    `/api/show`，以及若干 props/version 探测。DeepSeek 不提供这些路径，
    转发过去只会得到 404，甚至干扰 Hermes 初始化。
    """

    normalized = path.strip("/")
    if normalized in {"v1/models", "api/v1/models"}:
        return JSONResponse(
            {
                "object": "list",
                "data": [
                    {
                        "id": config.model,
                        "object": "model",
                        "owned_by": config.provider,
                    }
                ],
            }
        )
    if normalized == "api/tags":
        return JSONResponse(
            {
                "models": [
                    {
                        "name": config.model,
                        "model": config.model,
                        "modified_at": "2026-07-31T00:00:00Z",
                        "size": 0,
                        "digest": "",
                        "details": {"family": config.provider},
                    }
                ]
            }
        )
    if normalized == "api/show":
        return JSONResponse(
            {
                "model": config.model,
                "details": {"family": config.provider},
                "capabilities": ["completion", "tools"],
            }
        )
    if normalized in {"props", "v1/props"}:
        return JSONResponse(
            {
                "model": config.model,
                "provider": config.provider,
                "supports_tools": True,
                "supports_streaming": True,
            }
        )
    if normalized == "version":
        return JSONResponse({"version": "bugfix-model-gateway"})
    return None


def _override_model(body: bytes, config: ModelGatewayConfig) -> bytes:
    """统一由网关配置控制模型名，实现模型热切换。"""

    if not body:
        return body
    try:
        data = json.loads(body)
        if isinstance(data, dict):
            data["model"] = config.model
            return json.dumps(data, ensure_ascii=False).encode("utf-8")
    except json.JSONDecodeError:
        return body
    return body


def _join_url(base_url: str, path: str) -> str:
    base = base_url.rstrip("/")
    suffix = path.lstrip("/")
    if not suffix:
        return base
    if base.endswith("/v1") and suffix.startswith("v1/"):
        suffix = suffix[3:]
    return f"{base}/{suffix}"


def _forward_headers(request: Request, config: ModelGatewayConfig) -> dict[str, str]:
    headers: dict[str, str] = {}
    for key, value in request.headers.items():
        lowered = key.lower()
        if lowered in _HOP_BY_HOP_HEADERS or lowered in {
            "host",
            "authorization",
            "content-length",
        }:
            continue
        headers[key] = value
    headers["Authorization"] = f"Bearer {config.api_key.get_secret_value()}"
    return headers


async def _proxy_anthropic_chat(
    request: Request,
    body: bytes,
    config: ModelGatewayConfig,
) -> Response:
    """把 OpenAI Chat Completions 协议转换为 Anthropic Messages API。"""

    try:
        openai_payload = json.loads(body or b"{}")
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="请求体不是合法 JSON") from exc
    if not isinstance(openai_payload, dict):
        raise HTTPException(status_code=400, detail="请求体必须是 JSON 对象")

    anthropic_payload = _openai_to_anthropic_payload(openai_payload, config)
    url = _join_url(config.base_url, "/v1/messages")
    headers = {
        "x-api-key": config.api_key.get_secret_value(),
        "anthropic-version": config.anthropic_version,
        "content-type": "application/json",
    }
    client = httpx.AsyncClient(timeout=httpx.Timeout(60, read=None))
    try:
        if anthropic_payload.get("stream") is True:
            upstream_request = client.build_request(
                "POST",
                url,
                headers=headers,
                json=anthropic_payload,
            )
            response = await client.send(upstream_request, stream=True)
        else:
            response = await client.post(url, headers=headers, json=anthropic_payload)
    except httpx.HTTPError as exc:
        await client.aclose()
        await _append_gateway_diagnostic(
            {
                "event": "upstream_connection_error",
                "provider": config.provider,
                "configured_model": config.model,
                "path": "/v1/messages",
                "upstream_url": url,
                "exception_type": type(exc).__name__,
                "message": str(exc),
            }
        )
        raise HTTPException(status_code=502, detail=f"Anthropic 服务不可用：{exc}") from exc

    if response.is_error:
        content = await response.aread()
        await response.aclose()
        await client.aclose()
        await _append_gateway_diagnostic(
            {
                "event": "upstream_model_error",
                **_gateway_error_payload(
                    response,
                    content,
                    config=config,
                    path="/v1/messages",
                )["error"],
            }
        )
        return _gateway_error_response(
            response,
            content,
            config=config,
            path="/v1/messages",
        )

    if anthropic_payload.get("stream") is True:
        return StreamingResponse(
            _anthropic_stream_to_openai(response, client, config),
            status_code=response.status_code,
            media_type="text/event-stream",
        )

    content = await response.aread()
    await response.aclose()
    await client.aclose()
    converted = _anthropic_to_openai_response(json.loads(content), config)
    return JSONResponse(converted)


def _is_openai_chat_path(path: str) -> bool:
    normalized = path.strip("/")
    return normalized in {"chat/completions", "v1/chat/completions"}


def _openai_to_anthropic_payload(
    payload: dict[str, Any],
    config: ModelGatewayConfig,
) -> dict[str, Any]:
    messages = payload.get("messages")
    if not isinstance(messages, list):
        raise HTTPException(status_code=400, detail="OpenAI messages 必须是数组")

    system_parts: list[str] = []
    converted_messages: list[dict[str, Any]] = []
    for item in messages:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role", "user"))
        content = item.get("content", "")
        if role == "system":
            system_parts.append(_content_to_text(content))
            continue
        if role == "tool":
            converted_messages.append(
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": str(item.get("tool_call_id", "")),
                            "content": _content_to_text(content),
                        }
                    ],
                }
            )
            continue
        if role not in {"user", "assistant"}:
            role = "user"
        converted_messages.append(
            {"role": role, "content": _openai_content_to_anthropic(content)}
        )
        tool_calls = item.get("tool_calls")
        if role == "assistant" and isinstance(tool_calls, list):
            converted_messages[-1]["content"] = [
                *_ensure_content_blocks(converted_messages[-1]["content"]),
                *[
                    _openai_tool_call_to_anthropic(call)
                    for call in tool_calls
                    if isinstance(call, dict)
                ],
            ]

    result: dict[str, Any] = {
        "model": config.model,
        "messages": converted_messages,
        "max_tokens": int(
            payload.get("max_tokens") or payload.get("max_completion_tokens") or 4096
        ),
    }
    if system_parts:
        result["system"] = "\n\n".join(part for part in system_parts if part)
    for key in ("temperature", "top_p", "stop_sequences", "stream"):
        if key in payload:
            result[key] = payload[key]
    if "stop" in payload and "stop_sequences" not in result:
        stop = payload["stop"]
        result["stop_sequences"] = stop if isinstance(stop, list) else [stop]
    tools = payload.get("tools")
    if isinstance(tools, list):
        result["tools"] = [
            _openai_tool_to_anthropic(tool)
            for tool in tools
            if isinstance(tool, dict)
        ]
    return result


def _content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, dict):
                text = block.get("text")
                if isinstance(text, str):
                    parts.append(text)
            elif isinstance(block, str):
                parts.append(block)
        return "\n".join(parts)
    return "" if content is None else str(content)


def _openai_content_to_anthropic(content: Any) -> str | list[dict[str, Any]]:
    if isinstance(content, list):
        blocks: list[dict[str, Any]] = []
        for block in content:
            if isinstance(block, dict):
                block_type = block.get("type")
                if block_type == "text":
                    blocks.append({"type": "text", "text": str(block.get("text", ""))})
                elif block_type == "image_url":
                    image_url = block.get("image_url")
                    if isinstance(image_url, dict):
                        blocks.append(
                            {
                                "type": "image",
                                "source": {
                                    "type": "url",
                                    "url": str(image_url.get("url", "")),
                                },
                            }
                        )
        return blocks or ""
    return _content_to_text(content)


def _ensure_content_blocks(content: Any) -> list[dict[str, Any]]:
    if isinstance(content, list):
        return [block for block in content if isinstance(block, dict)]
    text = _content_to_text(content)
    return [{"type": "text", "text": text}] if text else []


def _openai_tool_to_anthropic(tool: dict[str, Any]) -> dict[str, Any]:
    function = _dict_or_empty(tool.get("function")) if tool.get("type") == "function" else tool
    return {
        "name": str(function.get("name", "tool")),
        "description": str(function.get("description", "")),
        "input_schema": function.get("parameters") or {"type": "object", "properties": {}},
    }


def _openai_tool_call_to_anthropic(call: dict[str, Any]) -> dict[str, Any]:
    function = _dict_or_empty(call.get("function"))
    arguments = function.get("arguments", "{}")
    try:
        parsed_input = json.loads(arguments) if isinstance(arguments, str) else arguments
    except json.JSONDecodeError:
        parsed_input = {"raw_arguments": arguments}
    return {
        "type": "tool_use",
        "id": str(call.get("id", "")),
        "name": str(function.get("name", "tool")),
        "input": parsed_input if isinstance(parsed_input, dict) else {"value": parsed_input},
    }


def _anthropic_to_openai_response(
    payload: dict[str, Any],
    config: ModelGatewayConfig,
) -> dict[str, Any]:
    content = payload.get("content", [])
    text_parts: list[str] = []
    tool_calls: list[dict[str, Any]] = []
    if isinstance(content, list):
        for block in content:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "text":
                text_parts.append(str(block.get("text", "")))
            elif block.get("type") == "tool_use":
                tool_calls.append(
                    {
                        "id": str(block.get("id", "")),
                        "type": "function",
                        "function": {
                            "name": str(block.get("name", "")),
                            "arguments": json.dumps(block.get("input") or {}, ensure_ascii=False),
                        },
                    }
                )
    message: dict[str, Any] = {"role": "assistant", "content": "".join(text_parts)}
    if tool_calls:
        message["tool_calls"] = tool_calls
    return {
        "id": str(payload.get("id", f"anthropic-{int(time.time())}")),
        "object": "chat.completion",
        "created": int(time.time()),
        "model": str(payload.get("model", config.model)),
        "choices": [
            {
                "index": 0,
                "message": message,
                "finish_reason": _anthropic_stop_reason(payload.get("stop_reason")),
            }
        ],
        "usage": _anthropic_usage_to_openai(payload.get("usage")),
    }


def _anthropic_stop_reason(value: Any) -> str | None:
    mapping = {
        "end_turn": "stop",
        "max_tokens": "length",
        "stop_sequence": "stop",
        "tool_use": "tool_calls",
    }
    return mapping.get(str(value))


def _anthropic_usage_to_openai(value: Any) -> dict[str, int]:
    if not isinstance(value, dict):
        return {}
    prompt_tokens = int(value.get("input_tokens") or 0)
    completion_tokens = int(value.get("output_tokens") or 0)
    return {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": prompt_tokens + completion_tokens,
    }


async def _anthropic_stream_to_openai(
    response: httpx.Response,
    client: httpx.AsyncClient,
    config: ModelGatewayConfig,
) -> AsyncIterator[bytes]:
    try:
        if response.is_error:
            body = await response.aread()
            yield body
            return
        async for line in response.aiter_lines():
            if not line.startswith("data: "):
                continue
            raw = line[6:].strip()
            if not raw:
                continue
            try:
                event = json.loads(raw)
            except json.JSONDecodeError:
                continue
            async for chunk in _anthropic_event_to_openai_chunks(event, config):
                yield chunk
        yield b"data: [DONE]\n\n"
    finally:
        await response.aclose()
        await client.aclose()


async def _anthropic_event_to_openai_chunks(
    event: dict[str, Any],
    config: ModelGatewayConfig,
) -> AsyncIterator[bytes]:
    event_type = str(event.get("type", ""))
    if event_type == "message_start":
        message = _dict_or_empty(event.get("message"))
        yield _openai_stream_chunk(
            {"role": "assistant"},
            config,
            chunk_id=str(message.get("id", "")),
            model=str(message.get("model", config.model)),
        )
    elif event_type == "content_block_delta":
        delta = _dict_or_empty(event.get("delta"))
        if delta.get("type") == "text_delta":
            yield _openai_stream_chunk({"content": str(delta.get("text", ""))}, config)
    elif event_type == "message_delta":
        delta = _dict_or_empty(event.get("delta"))
        yield _openai_stream_chunk(
            {},
            config,
            finish_reason=_anthropic_stop_reason(delta.get("stop_reason")),
        )


def _openai_stream_chunk(
    delta: dict[str, Any],
    config: ModelGatewayConfig,
    *,
    chunk_id: str = "",
    model: str = "",
    finish_reason: str | None = None,
) -> bytes:
    payload = {
        "id": chunk_id or f"chatcmpl-anthropic-{int(time.time())}",
        "object": "chat.completion.chunk",
        "created": int(time.time()),
        "model": model or config.model,
        "choices": [{"index": 0, "delta": delta, "finish_reason": finish_reason}],
    }
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n".encode()


def _dict_or_empty(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _response_headers(response: httpx.Response) -> dict[str, str]:
    headers: dict[str, str] = {}
    for key, value in response.headers.items():
        lowered = key.lower()
        if lowered in _HOP_BY_HOP_HEADERS or lowered in {"content-length", "content-encoding"}:
            continue
        headers[key] = value
    return headers


def _is_stream_response(response: httpx.Response) -> bool:
    content_type = response.headers.get("content-type", "")
    return "text/event-stream" in content_type.lower()


async def _stream_and_close(
    response: httpx.Response,
    client: httpx.AsyncClient,
    trace: dict[str, Any] | None = None,
) -> AsyncIterator[bytes]:
    bytes_sent = 0
    try:
        async for chunk in response.aiter_bytes():
            bytes_sent += len(chunk)
            yield chunk
    finally:
        await response.aclose()
        await client.aclose()
        if trace is not None:
            await _append_gateway_diagnostic(
                {
                    "event": "upstream_stream_closed",
                    "provider": trace["provider"],
                    "configured_model": trace["configured_model"],
                    "path": trace["path"],
                    "duration_seconds": round(time.time() - trace["started_at"], 3),
                    "response_bytes": bytes_sent,
                }
            )


def _should_trace_request(path: str) -> bool:
    """只记录关键模型调用耗时，避免普通探测日志过多。"""

    return _is_openai_chat_path(path)


def _gateway_error_response(
    response: httpx.Response,
    content: bytes,
    *,
    config: ModelGatewayConfig,
    path: str,
) -> JSONResponse:
    """把上游模型错误转换为可观测、可脱敏的统一错误结构。

    Hermes 在工具调用失败时经常只保留 `HTTP 500: Internal Server Error`，
    如果网关继续原样透传，上层工作流就无法判断到底是余额、认证、限流、
    模型名还是供应商临时故障。这里不记录 API Key，只保留排障必需字段。
    """

    return JSONResponse(
        status_code=response.status_code,
        content=_gateway_error_payload(response, content, config=config, path=path),
    )


def _gateway_error_payload(
    response: httpx.Response,
    content: bytes,
    *,
    config: ModelGatewayConfig,
    path: str,
) -> dict[str, Any]:
    """构建网关错误响应和持久诊断共用的脱敏结构。"""

    return {
        "error": {
            "type": "upstream_model_error",
            "message": "上游模型服务返回错误，已由内部模型网关透传诊断信息",
            "provider": config.provider,
            "configured_model": config.model,
            "upstream_status_code": response.status_code,
            "upstream_reason": response.reason_phrase,
            "upstream_path": path,
            "upstream_content_type": response.headers.get("content-type", ""),
            "upstream_request_id": _first_header(
                response,
                (
                    "x-request-id",
                    "request-id",
                    "x-ds-trace-id",
                    "cf-ray",
                ),
            ),
            "upstream_body": _decode_error_body(content),
        }
    }


def _decode_error_body(content: bytes) -> Any:
    """尽量保留上游错误 JSON；非 JSON 时返回截断文本。"""

    text = content.decode("utf-8", errors="replace").strip()
    if not text:
        return ""
    text = text[-_MAX_UPSTREAM_ERROR_BODY_CHARS:]
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def _first_header(response: httpx.Response, candidates: tuple[str, ...]) -> str:
    """读取常见请求 ID，方便用户去供应商后台或客服侧定位。"""

    for key in candidates:
        value = response.headers.get(key)
        if value:
            return value
    return ""


async def _append_gateway_diagnostic(entry: dict[str, Any]) -> None:
    """追加一行 JSONL 诊断日志；失败时不影响网关主流程。"""

    payload = {
        "timestamp": time.time(),
        **entry,
    }

    def write_line() -> None:
        path = _diagnostics_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(
            _truncate_diagnostic(payload),
            ensure_ascii=False,
            default=str,
        )
        with path.open("a", encoding="utf-8") as file:
            file.write(line + "\n")

    try:
        await asyncio.to_thread(write_line)
    except OSError:
        return


def _diagnostics_path() -> Path:
    """返回模型网关诊断文件路径。"""

    return default_gateway_config_path().parent / "gateway-diagnostics.jsonl"


def _truncate_diagnostic(value: Any) -> Any:
    """限制诊断日志体积，避免异常响应过长撑爆本地文件。"""

    if isinstance(value, str):
        return value[-_MAX_DIAGNOSTIC_VALUE_CHARS:]
    if isinstance(value, dict):
        return {key: _truncate_diagnostic(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_truncate_diagnostic(item) for item in value[-20:]]
    return value
