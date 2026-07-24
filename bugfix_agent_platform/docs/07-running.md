# 运行与验证手册

文档状态：Implemented  
版本：0.1  
日期：2026-07-24

## 1. 环境要求

- Python 3.11 至 3.14。
- Docker 与 Docker Compose。
- LangSmith API Key。
- 真实 Agent 模式需要 DeepSeek API Key。

第一阶段没有 Standalone Agent Server License，使用 `langgraph dev + Studio`。该方式适合开发和验收，不视为生产部署。

## 2. 安装

```bash
cd bugfix_agent_platform/backend
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev,sandbox]'
cp .env.example .env
```

推荐在团队和 CI 中使用锁文件：

```bash
cd bugfix_agent_platform/backend
uv sync --all-extras --locked
cp .env.example .env
```

编辑 `backend/.env`：

```text
LANGSMITH_API_KEY=<你的 LangSmith Key>
LANGSMITH_PROJECT=bugfix-agent-platform-dev
LANGSMITH_TRACING=true
```

## 3. Fake Runtime 验证工作流

Fake Runtime 只用于验证拓扑、路由、并行、返工和人工中断，不代表真实多 Agent 效果。

保持：

```text
BUGFIX_AGENT_RUNTIME=fake
BUGFIX_TEST_RUNNER=fake
```

启动：

```bash
cd backend
.venv/bin/langgraph dev --no-browser
```

在 Studio 中选择 `bugfix` 图，输入：

```json
{
  "project_path": "division_bug",
  "bug_title": "除零错误被静默吞掉",
  "bug_description": "safe_divide(10, 0) 应抛出 ValueError，当前返回 0。",
  "reproduction_steps": [
    "调用 safe_divide(10, 0)",
    "观察返回值"
  ],
  "expected_behavior": "抛出 ValueError",
  "actual_behavior": "返回 0",
  "test_command": [
    "python",
    "-m",
    "pytest",
    "-q"
  ]
}
```

工作流会在 `human_approval` 暂停。恢复值：

```json
{
  "approved": true
}
```

若要验证人工拒绝返工：

```json
{
  "approved": false,
  "feedback": "请增加除数为零的边界测试"
}
```

## 4. 启动 Hermes 与 Sandbox Runner

### 4.1 准备 Compose 环境

```bash
cd deploy/compose
cp .env.example .env
```

编辑 `deploy/compose/.env`：

```text
BUGFIX_HERMES_API_KEY=<至少 8 个字符的内部密钥>
DEEPSEEK_API_KEY=<DeepSeek Key>
BUGFIX_SANDBOX_API_KEY=<至少 8 个字符的内部密钥>
BUGFIX_HOST_WORKSPACE_ROOT=<backend/.runtime/workspaces 的绝对路径>
HERMES_UID=<执行 id -u 得到的值>
HERMES_GID=<执行 id -g 得到的值>
```

先构建无网络测试使用的 Python 镜像，再启动依赖：

```bash
docker compose --profile build build python-test-image
docker compose up -d --build
docker compose ps
```

Hermes 使用官方 `nousresearch/hermes-agent` 镜像。测试阶段可使用 `latest`，形成可重复发布版本前必须把 `HERMES_IMAGE` 固定到经过验证的版本或 Digest。

Sandbox Runner 是唯一挂载 Docker Socket 的服务，因此其进程具备创建容器所需权限；Runner 根文件系统为只读。Hermes 和 LangGraph 均不挂载 Docker Socket，实际测试容器以 `65534:65534`、无网络、只读根文件系统、删除全部 Linux Capability 的方式运行。

默认 `bugfix-python-test:0.1.0` 镜像预装 pytest。后续支持带项目依赖的真实仓库时，应按项目配置选择经过审核的预构建镜像，不能在无网络 Sandbox 中临时下载依赖。

### 4.2 切换后端到真实模式

编辑 `backend/.env`：

```text
BUGFIX_AGENT_RUNTIME=hermes
BUGFIX_TEST_RUNNER=sandbox_http
BUGFIX_HERMES_BASE_URL=http://127.0.0.1:8642
BUGFIX_HERMES_API_KEY=<与 Compose 相同>
BUGFIX_HERMES_MODEL=deepseek-v4-pro
BUGFIX_SANDBOX_BASE_URL=http://127.0.0.1:8090
BUGFIX_SANDBOX_API_KEY=<与 Compose 相同>
```

重新启动 `langgraph dev`，再在 Studio 中提交同一输入。

## 5. Studio 中应看到的路径

正常路径：

```text
intake
→ triage
→ investigation
→ aggregate_investigation
→ repair
→ validation
→ human_approval
→ deliver
```

调查子图内部：

```text
supervisor_agent
→ investigator_agent × N
```

验证子图内部：

```text
run_tests ───────┐
                 ├→ quality_gate
reviewer_agent ──┘
```

失败返工：

```text
validation
→ repair
→ validation
```

Hermes 长任务状态会作为 Custom Stream Event 写入当前节点，包括远端 Run ID 和状态变化。节点输入输出、Prompt、工具调用和耗时由 LangSmith Trace 记录。

Hermes Runs API 当前没有提供平台可依赖的逐请求工具强制白名单。平台会把 Agent Spec 中的工具策略加入 Prompt，并在分诊、主管、调查和审查 Agent 前后计算完整工作区指纹；只要非 Fixer 产生任何文件净变更，该 Run 就会失败，避免越权修改被静默带入 Patch。

## 6. 产物位置

```text
backend/.runtime/
├── workspaces/<run_id>/project/
└── artifacts/<run_id>/
    ├── changes.patch
    └── summary.json
```

源项目目录只读访问，Agent 只修改运行副本。

## 7. 自动检查

```bash
./scripts/check.sh
```

等价于：

```bash
backend/.venv/bin/ruff check backend/src backend/tests
backend/.venv/bin/mypy backend/src
backend/.venv/bin/pytest backend/tests
docker compose -f deploy/compose/compose.yaml config
```

## 8. Skill 隔离

- 项目 Skill：`skills/project/`，挂载到 `/opt/bugfix/skills/project:ro`。
- Hermes 生成 Skill：Hermes 数据卷内的 `/opt/data/skills/`，可自主创建和修改。
- `skills.write_approval=false`，不要求人工批准生成 Skill。

共享 Profile 会让不同角色共享生成 Skill。Trace 会保留 `agent_id`、Prompt 和运行信息；若发现跨角色污染，再拆成多个 Profile。
