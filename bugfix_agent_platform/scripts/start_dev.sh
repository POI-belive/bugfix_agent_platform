#!/usr/bin/env bash

set -euo pipefail

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
backend_root="${project_root}/backend"
expected_conda_env="bugfix_agent_platform"

if [[ "${CONDA_DEFAULT_ENV:-}" != "${expected_conda_env}" ]]; then
  echo "当前未激活 Conda 环境 ${expected_conda_env}。" >&2
  echo "请先执行：conda activate ${expected_conda_env}" >&2
  exit 1
fi

if [[ ! -f "${backend_root}/.env" ]]; then
  echo "缺少 backend/.env，请先复制 backend/.env.example 并配置 LangSmith Key。" >&2
  exit 1
fi

if ! command -v langgraph >/dev/null 2>&1; then
  echo "当前 Conda 环境未安装 langgraph CLI，请重新安装项目依赖。" >&2
  exit 1
fi

cd "${backend_root}"
# 测试项目位于 backend/.runtime 下，Agent 修改 Python 文件会触发默认热重载，
# 进而取消正在执行的节点。开发阶段关闭热重载，代码变更后由开发者手动重启。
exec langgraph dev --no-browser --no-reload
