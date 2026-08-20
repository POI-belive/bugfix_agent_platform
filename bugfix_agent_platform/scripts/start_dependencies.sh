#!/usr/bin/env bash

set -euo pipefail

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
compose_root="${project_root}/deploy/compose"

if [[ ! -f "${compose_root}/.env" ]]; then
  echo "缺少 deploy/compose/.env，请先复制 .env.example 并填写密钥和绝对路径。" >&2
  exit 1
fi

mkdir -p "${project_root}/backend/.runtime/hermes-generated-skills"
mkdir -p "${project_root}/backend/.runtime/hermes-readonly-skills"

readonly_skill_count="$(
  find "${project_root}/backend/.runtime/hermes-readonly-skills" -name SKILL.md -print 2>/dev/null | wc -l
)"
readonly_skill_count="${readonly_skill_count//[[:space:]]/}"
if [[ "${readonly_skill_count}" != "0" ]]; then
  backup_root="${project_root}/backend/.runtime/hermes-readonly-skills-backups"
  backup_dir="${backup_root}/readonly-$(date +%Y%m%d-%H%M%S)"
  mkdir -p "${backup_root}"
  mv "${project_root}/backend/.runtime/hermes-readonly-skills" "${backup_dir}"
  mkdir -p "${project_root}/backend/.runtime/hermes-readonly-skills"
  echo "已隔离只读 Hermes 域中 ${readonly_skill_count} 个非预期 Skill：${backup_dir}"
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
