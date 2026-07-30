#!/usr/bin/env bash

set -euo pipefail

# 对本地开发环境做只读诊断，不启动服务，也不打印任何密钥。
project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
expected_conda_env="bugfix_agent_platform"
has_warning=0

echo "项目根目录：${project_root}"

if [[ "${CONDA_DEFAULT_ENV:-}" == "${expected_conda_env}" ]]; then
  echo "[通过] Conda 环境：${expected_conda_env}"
else
  echo "[失败] 请先执行：conda activate ${expected_conda_env}" >&2
  exit 1
fi

if [[ "${PYTHONNOUSERSITE:-}" == "1" ]]; then
  echo "[通过] 已隔离用户级 Python 包"
else
  echo "[警告] PYTHONNOUSERSITE 未生效，重新激活 Conda 环境后再试。" >&2
  has_warning=1
fi

python - <<'PY'
import sys

import fastapi
import langgraph
import pydantic

print(f"[通过] Python：{sys.executable}")
print(f"[通过] FastAPI：{fastapi.__file__}")
print(f"[通过] LangGraph：{langgraph.__file__}")
print(f"[通过] Pydantic：{pydantic.__file__}")
PY

if [[ -f "${project_root}/backend/.env" ]]; then
  echo "[通过] backend/.env 已生成"
else
  echo "[失败] 缺少 backend/.env" >&2
  exit 1
fi

if [[ -f "${project_root}/deploy/compose/.env" ]]; then
  echo "[通过] deploy/compose/.env 已生成"
else
  echo "[失败] 缺少 deploy/compose/.env" >&2
  exit 1
fi

if grep -Eq '^LANGSMITH_API_KEY=.+$' "${project_root}/backend/.env"; then
  echo "[通过] LangSmith API Key 已填写"
else
  echo "[待配置] backend/.env 中尚未填写 LANGSMITH_API_KEY"
  has_warning=1
fi

gateway_config="${project_root}/backend/.runtime/model-gateway/config.json"
if [[ -f "${gateway_config}" ]] && grep -Eq '"api_key"[[:space:]]*:[[:space:]]*"[^"]+"' "${gateway_config}"; then
  echo "[通过] 模型网关 API Key 已填写"
else
  echo "[待配置] 请在前端“模型配置”页面填写 DeepSeek API Key"
  has_warning=1
fi

if command -v docker >/dev/null 2>&1; then
  if docker info >/dev/null 2>&1; then
    echo "[通过] Docker 服务正在运行"
  else
    echo "[待处理] 已安装 Docker，但 Docker Desktop 尚未启动"
    has_warning=1
  fi
else
  echo "[待处理] 未找到 Docker 命令"
  has_warning=1
fi

if [[ "${has_warning}" == "0" ]]; then
  echo "环境诊断全部通过。"
else
  echo "基础环境可用，但仍有上述待配置项。"
fi
