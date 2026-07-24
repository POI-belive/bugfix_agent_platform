#!/usr/bin/env bash

set -euo pipefail

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
backend_root="${project_root}/backend"

if [[ ! -f "${backend_root}/.env" ]]; then
  echo "缺少 backend/.env，请先复制 backend/.env.example 并配置 LangSmith Key。" >&2
  exit 1
fi

cd "${backend_root}"
exec .venv/bin/langgraph dev --no-browser

