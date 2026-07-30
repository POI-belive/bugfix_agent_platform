#!/usr/bin/env bash

set -euo pipefail

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
compose_root="${project_root}/deploy/compose"

if [[ ! -f "${compose_root}/.env" ]]; then
  echo "缺少 deploy/compose/.env，请先复制 .env.example 并填写密钥和绝对路径。" >&2
  exit 1
fi

# 测试容器禁止联网，因此先构建包含 pytest 的受控镜像。
docker compose \
  --env-file "${compose_root}/.env" \
  -f "${compose_root}/compose.yaml" \
  --profile build \
  build python-test-image

docker compose \
  --env-file "${compose_root}/.env" \
  -f "${compose_root}/compose.yaml" \
  up -d --build model-gateway hermes-readonly hermes-fixer sandbox-runner

docker compose \
  --env-file "${compose_root}/.env" \
  -f "${compose_root}/compose.yaml" \
  ps
