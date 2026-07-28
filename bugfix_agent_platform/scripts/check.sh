#!/usr/bin/env bash

set -euo pipefail

# 始终以脚本所在项目根目录为基准，避免调用位置影响结果。
project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
expected_conda_env="bugfix_agent_platform"

if [[ "${CONDA_DEFAULT_ENV:-}" != "${expected_conda_env}" ]]; then
  echo "当前未激活 Conda 环境 ${expected_conda_env}。" >&2
  echo "请先执行：conda activate ${expected_conda_env}" >&2
  exit 1
fi

for command_name in python ruff mypy pytest uv; do
  if ! command -v "${command_name}" >/dev/null 2>&1; then
    echo "当前 Conda 环境缺少命令：${command_name}" >&2
    exit 1
  fi
done

ruff check \
  "${project_root}/backend/src" \
  "${project_root}/backend/tests"
mypy "${project_root}/backend/src"
pytest "${project_root}/backend/tests"
UV_CACHE_DIR="${project_root}/backend/.runtime/uv-cache" \
  uv lock \
  --project "${project_root}/backend" \
  --check

# 只解析 Compose，不启动或修改容器。
if command -v docker >/dev/null 2>&1; then
  BUGFIX_HERMES_API_KEY="validation-only-key" \
  DEEPSEEK_API_KEY="validation-only-key" \
  BUGFIX_SANDBOX_API_KEY="validation-only-key" \
  BUGFIX_HOST_WORKSPACE_ROOT="${project_root}/backend/.runtime/workspaces" \
  docker compose -f "${project_root}/deploy/compose/compose.yaml" config --quiet
else
  echo "警告：未找到 Docker，已跳过 Compose 配置检查。" >&2
fi

echo "全部检查通过。"
