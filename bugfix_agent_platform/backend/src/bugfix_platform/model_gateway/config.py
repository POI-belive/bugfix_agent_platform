"""模型网关的热更新配置。"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, SecretStr

ModelProvider = Literal["deepseek", "openai", "anthropic"]

_DEFAULT_BASE_URLS: dict[str, str] = {
    "deepseek": "https://api.deepseek.com",
    "openai": "https://api.openai.com",
    "anthropic": "https://api.anthropic.com",
}

_DEFAULT_MODELS: dict[str, str] = {
    "deepseek": "deepseek-v4-pro",
    "openai": "gpt-5.1",
    "anthropic": "claude-sonnet-4-5",
}


class ModelGatewayConfig(BaseModel):
    """网关运行时配置；每次请求前重新读取即可热更新。"""

    provider: ModelProvider = "deepseek"
    api_key: SecretStr = SecretStr("")
    base_url: str = "https://api.deepseek.com"
    model: str = "deepseek-v4-pro"
    anthropic_version: str = "2023-06-01"

    @property
    def api_key_configured(self) -> bool:
        return bool(self.api_key.get_secret_value().strip())


class PublicModelGatewayConfig(BaseModel):
    """可返回给前端的配置视图，不包含明文密钥。"""

    provider: ModelProvider = "deepseek"
    api_key_configured: bool
    api_key_hint: str = ""
    base_url: str = "https://api.deepseek.com"
    model: str = "deepseek-v4-pro"
    anthropic_version: str = "2023-06-01"
    restart_required: bool = False
    restart_command: str = "./scripts/start_dependencies.sh"


class ModelGatewayConfigUpdate(BaseModel):
    """前端更新配置的请求体。空密钥表示保持原值。"""

    provider: ModelProvider = "deepseek"
    api_key: SecretStr | None = Field(default=None, max_length=500)
    base_url: str = Field(default="", max_length=500)
    model: str = Field(default="", max_length=120)
    anthropic_version: str = Field(default="2023-06-01", max_length=40)


class ModelGatewayConfigStore:
    """基于 JSON 文件的配置仓库，方便 MVP 本地和 Docker 共享。"""

    def __init__(self, path: Path) -> None:
        self._path = path

    @property
    def path(self) -> Path:
        return self._path

    def read(self) -> ModelGatewayConfig:
        """读取当前配置；文件不存在时返回默认值。"""

        if not self._path.is_file():
            return ModelGatewayConfig()
        raw = json.loads(self._path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("模型网关配置文件顶层必须是对象")
        return ModelGatewayConfig.model_validate(raw)

    def update(self, payload: ModelGatewayConfigUpdate) -> ModelGatewayConfig:
        """更新配置并原子写入。"""

        current = self.read()
        base_url = payload.base_url.strip() or _DEFAULT_BASE_URLS[payload.provider]
        model = payload.model.strip() or _DEFAULT_MODELS[payload.provider]
        if not base_url:
            raise ValueError("模型 Base URL 不能为空")
        if not model:
            raise ValueError("模型名不能为空")
        api_key = current.api_key.get_secret_value() if current.provider == payload.provider else ""
        if payload.api_key is not None:
            candidate = payload.api_key.get_secret_value().strip()
            if candidate:
                api_key = candidate
        updated = ModelGatewayConfig(
            provider=payload.provider,
            api_key=SecretStr(api_key),
            base_url=base_url,
            model=model,
            anthropic_version=payload.anthropic_version.strip() or "2023-06-01",
        )
        self.write(updated)
        return updated

    def write(self, config: ModelGatewayConfig) -> None:
        """原子写入配置，避免网关读到半截 JSON。"""

        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self._path.with_suffix(f"{self._path.suffix}.tmp")
        payload = config.model_dump(mode="json")
        payload["api_key"] = config.api_key.get_secret_value()
        tmp_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        os.replace(tmp_path, self._path)

    def public(self) -> PublicModelGatewayConfig:
        config = self.read()
        return PublicModelGatewayConfig(
            provider=config.provider,
            api_key_configured=config.api_key_configured,
            api_key_hint=_mask_secret(config.api_key.get_secret_value()),
            base_url=config.base_url,
            model=config.model,
            anthropic_version=config.anthropic_version,
        )


def default_base_url(provider: ModelProvider) -> str:
    return _DEFAULT_BASE_URLS[provider]


def default_model(provider: ModelProvider) -> str:
    return _DEFAULT_MODELS[provider]


def _mask_secret(value: str) -> str:
    stripped = value.strip()
    if not stripped:
        return ""
    suffix = stripped[-4:] if len(stripped) >= 4 else stripped
    return f"已配置，末尾 {suffix}"


def default_gateway_config_path() -> Path:
    """返回默认配置文件路径。"""

    env_path = os.environ.get("BUGFIX_MODEL_GATEWAY_CONFIG")
    if env_path:
        return Path(env_path).expanduser().resolve()
    return Path(__file__).resolve().parents[3] / ".runtime" / "model-gateway" / "config.json"
