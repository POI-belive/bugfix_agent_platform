"""模型网关配置与请求改写测试。"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from pydantic import SecretStr

from bugfix_platform.model_gateway.app import (
    _anthropic_to_openai_response,
    _append_gateway_diagnostic,
    _diagnostics_path,
    _forward_headers,
    _gateway_error_payload,
    _gateway_error_response,
    _join_url,
    _model_probe_response,
    _openai_to_anthropic_payload,
    _override_model,
)
from bugfix_platform.model_gateway.config import (
    ModelGatewayConfig,
    ModelGatewayConfigStore,
    ModelGatewayConfigUpdate,
)


def test_gateway_config_store_masks_secret_and_keeps_key_on_empty_update(
    tmp_path: Path,
) -> None:
    """空 Key 更新不应清掉已有密钥。"""

    store = ModelGatewayConfigStore(tmp_path / "config.json")
    store.write(
        ModelGatewayConfig(
            api_key=SecretStr("sk-old-1234"),
            base_url="https://old.example",
            model="old-model",
        )
    )

    updated = store.update(
        ModelGatewayConfigUpdate(
            provider="deepseek",
            api_key=SecretStr(""),
            base_url="https://api.deepseek.com",
            model="deepseek-chat",
        )
    )
    public = store.public()

    assert updated.api_key.get_secret_value() == "sk-old-1234"
    assert public.api_key_hint == "已配置，末尾 1234"
    assert public.model == "deepseek-chat"


def test_gateway_overrides_request_model() -> None:
    """网关统一覆盖上游请求模型，实现模型热切换。"""

    config = ModelGatewayConfig(
        api_key=SecretStr("sk-test"),
        model="deepseek-chat",
    )
    body = json.dumps({"model": "old-model", "messages": []}).encode("utf-8")

    rewritten = json.loads(_override_model(body, config))

    assert rewritten["model"] == "deepseek-chat"
    assert rewritten["messages"] == []


def test_gateway_join_url_avoids_duplicate_v1_prefix() -> None:
    """用户把 Base URL 配到 /v1 时，不应重复拼接 v1。"""

    assert (
        _join_url("https://api.deepseek.com/v1", "/v1/chat/completions")
        == "https://api.deepseek.com/v1/chat/completions"
    )


def test_gateway_drops_stale_content_length_when_forwarding() -> None:
    """网关改写模型字段后，必须让 HTTP 客户端重新计算 Content-Length。"""

    request = httpx.Request(
        "POST",
        "http://gateway.test/chat/completions",
        headers={
            "Host": "gateway.test",
            "Authorization": "Bearer internal",
            "Content-Length": "12",
            "Content-Type": "application/json",
        },
    )
    config = ModelGatewayConfig(api_key=SecretStr("sk-upstream"))

    headers = _forward_headers(request, config)  # type: ignore[arg-type]
    normalized = {key.lower(): value for key, value in headers.items()}

    assert "Content-Length" not in headers
    assert "content-length" not in normalized
    assert headers["Authorization"] == "Bearer sk-upstream"
    assert normalized["content-type"] == "application/json"


def test_gateway_handles_hermes_model_probe_locally() -> None:
    """Hermes 的模型探测接口不应继续转发到 DeepSeek。"""

    config = ModelGatewayConfig(
        provider="deepseek",
        api_key=SecretStr("sk-test"),
        model="deepseek-v4-pro",
    )

    models = _model_probe_response("api/v1/models", config)
    tags = _model_probe_response("api/tags", config)
    props = _model_probe_response("v1/props", config)
    version = _model_probe_response("version", config)

    assert models is not None
    assert json.loads(models.body)["data"][0]["id"] == "deepseek-v4-pro"
    assert tags is not None
    assert json.loads(tags.body)["models"][0]["model"] == "deepseek-v4-pro"
    assert props is not None
    assert json.loads(props.body)["supports_tools"] is True
    assert version is not None
    assert json.loads(version.body)["version"] == "bugfix-model-gateway"


def test_gateway_wraps_upstream_error_without_secret() -> None:
    """上游模型错误应带诊断信息，但不能泄漏 API Key。"""

    config = ModelGatewayConfig(
        provider="deepseek",
        api_key=SecretStr("sk-sensitive"),
        model="deepseek-v4-pro",
    )
    upstream_response = httpx.Response(
        402,
        json={"error": {"message": "Insufficient Balancer", "type": "payment_required"}},
        headers={"x-request-id": "req-123"},
    )

    response = _gateway_error_response(
        upstream_response,
        upstream_response.content,
        config=config,
        path="v1/chat/completions",
    )
    payload = json.loads(response.body)

    assert response.status_code == 402
    assert payload["error"]["provider"] == "deepseek"
    assert payload["error"]["configured_model"] == "deepseek-v4-pro"
    assert payload["error"]["upstream_status_code"] == 402
    assert payload["error"]["upstream_body"]["error"]["message"] == "Insufficient Balancer"
    assert "sk-sensitive" not in response.body.decode()


def test_gateway_error_payload_is_reusable_and_sanitized() -> None:
    """错误响应和诊断日志共用结构，不能包含密钥。"""

    config = ModelGatewayConfig(
        provider="openai",
        api_key=SecretStr("sk-sensitive"),
        model="gpt-5.1",
    )
    upstream_response = httpx.Response(
        401,
        json={"error": {"message": "invalid api key"}},
        headers={"request-id": "req-openai"},
    )

    payload = _gateway_error_payload(
        upstream_response,
        upstream_response.content,
        config=config,
        path="v1/chat/completions",
    )
    serialized = json.dumps(payload, ensure_ascii=False)

    assert payload["error"]["provider"] == "openai"
    assert payload["error"]["upstream_request_id"] == "req-openai"
    assert payload["error"]["upstream_body"]["error"]["message"] == "invalid api key"
    assert "sk-sensitive" not in serialized


@pytest.mark.asyncio
async def test_gateway_appends_diagnostic_log(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """模型网关诊断日志应写入配置目录，便于 Docker 宿主机读取。"""

    config_path = tmp_path / "model-gateway" / "config.json"
    monkeypatch.setenv("BUGFIX_MODEL_GATEWAY_CONFIG", str(config_path))

    await _append_gateway_diagnostic(
        {
            "event": "upstream_model_error",
            "provider": "deepseek",
            "configured_model": "deepseek-v4-pro",
            "message": "HTTP 500",
        }
    )

    assert _diagnostics_path() == config_path.parent / "gateway-diagnostics.jsonl"
    content = _diagnostics_path().read_text(encoding="utf-8")
    payload = json.loads(content)
    assert payload["event"] == "upstream_model_error"
    assert payload["provider"] == "deepseek"
    assert payload["configured_model"] == "deepseek-v4-pro"


def test_anthropic_adapter_converts_openai_request() -> None:
    """Claude 原生 Messages API 使用不同结构，网关需要转换。"""

    config = ModelGatewayConfig(
        provider="anthropic",
        api_key=SecretStr("sk-ant-test"),
        model="claude-sonnet-4-5",
    )
    payload = {
        "model": "old-model",
        "messages": [
            {"role": "system", "content": "你是代码助手。"},
            {"role": "user", "content": "修复 bug"},
        ],
        "tools": [
            {
                "type": "function",
                "function": {
                    "name": "read_file",
                    "description": "读取文件",
                    "parameters": {"type": "object", "properties": {}},
                },
            }
        ],
    }

    converted = _openai_to_anthropic_payload(payload, config)

    assert converted["model"] == "claude-sonnet-4-5"
    assert converted["system"] == "你是代码助手。"
    assert converted["messages"] == [{"role": "user", "content": "修复 bug"}]
    assert converted["tools"][0]["name"] == "read_file"


def test_anthropic_adapter_converts_response_to_openai_shape() -> None:
    """网关对 Hermes 返回 OpenAI Chat Completions 风格响应。"""

    config = ModelGatewayConfig(provider="anthropic", model="claude-sonnet-4-5")
    response = {
        "id": "msg_1",
        "model": "claude-sonnet-4-5",
        "stop_reason": "end_turn",
        "content": [{"type": "text", "text": "修好了"}],
        "usage": {"input_tokens": 10, "output_tokens": 3},
    }

    converted = _anthropic_to_openai_response(response, config)

    assert converted["object"] == "chat.completion"
    assert converted["choices"][0]["message"]["content"] == "修好了"
    assert converted["choices"][0]["finish_reason"] == "stop"
    assert converted["usage"]["total_tokens"] == 13
