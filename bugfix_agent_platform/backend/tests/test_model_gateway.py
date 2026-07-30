"""模型网关配置与请求改写测试。"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import SecretStr

from bugfix_platform.model_gateway.app import (
    _anthropic_to_openai_response,
    _join_url,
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
