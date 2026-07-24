#!/usr/bin/env bash

set -euo pipefail

# 始终以脚本所在项目根目录为基准，避免调用位置影响结果。
project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
python_bin="${project_root}/backend/.venv/bin/python"

if [[ ! -x "${python_bin}" ]]; then
  echo "未找到 backend/.venv，请先按 docs/07-running.md 安装依赖。" >&2
  exit 1
fi

"${project_root}/backend/.venv/bin/ruff" check \
  "${project_root}/backend/src" \
  "${project_root}/backend/tests"
"${project_root}/backend/.venv/bin/mypy" "${project_root}/backend/src"
"${project_root}/backend/.venv/bin/pytest" "${project_root}/backend/tests"
UV_CACHE_DIR="${project_root}/backend/.runtime/uv-cache" \
  "${project_root}/backend/.venv/bin/uv" lock \
  --project "${project_root}/backend" \
  --check

# 只解析 Compose，不启动或修改容器。
BUGFIX_HERMES_API_KEY="validation-only-key" \
DEEPSEEK_API_KEY="validation-only-key" \
BUGFIX_SANDBOX_API_KEY="validation-only-key" \
BUGFIX_HOST_WORKSPACE_ROOT="${project_root}/backend/.runtime/workspaces" \
docker compose -f "${project_root}/deploy/compose/compose.yaml" config --quiet

echo "全部检查通过。"
