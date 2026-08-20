# 运行与验证手册

文档状态：Implemented  
版本：0.2
日期：2026-07-28

## 1. 环境要求

- Python 3.11 至 3.14。
- Docker 与 Docker Compose。
- LangSmith API Key。
- 真实 Agent 模式需要 DeepSeek、OpenAI 或 Claude/Anthropic API Key。

第一阶段没有 Standalone Agent Server License，使用 `langgraph dev + Studio`。该方式适合开发和验收，不视为生产部署。

## 2. 安装

```bash
cd bugfix_agent_platform
conda activate bugfix_agent_platform
python -m pip install -e './backend[dev,sandbox]'
```

项目提供 `backend/environment.yml`，新机器可以直接创建同名环境：

```bash
conda env create -f backend/environment.yml
conda activate bugfix_agent_platform
```

项目的本地 `.env` 已根据当前目录生成。需要编辑 `backend/.env`：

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
./scripts/start_dev.sh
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
  "risk_override": true,
  "test_command": [
    "python",
    "-m",
    "pytest",
    "-q"
  ]
}
```

`risk_override=true` 只用于这个受控样例，避免分诊把除零异常判为高风险后先进入人工信息确认；真实项目不要默认开启。

也可以只提交最少输入，让分诊 Agent 自己从项目代码、测试和 BUG.md 中推断问题：

```json
{
  "project_path": "division_bug",
  "risk_override": false,
  "test_command": [
    "python",
    "-m",
    "pytest",
    "-q"
  ]
}
```

当证据不足时，工作流会进入信息补充节点，而不是在入口处拒绝运行。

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
BUGFIX_MODEL_GATEWAY_API_KEY=bugfix-model-gateway-internal
BUGFIX_SANDBOX_API_KEY=<至少 8 个字符的内部密钥>
BUGFIX_HOST_WORKSPACE_ROOT=<backend/.runtime/workspaces 的绝对路径>
HERMES_UID=<执行 id -u 得到的值>
HERMES_GID=<执行 id -g 得到的值>
```

模型供应商、API Key、Base URL 和默认模型在前端“模型配置”页面填写。保存后写入
`backend/.runtime/model-gateway/config.json`，模型网关每次请求都会读取最新配置，
因此 Key、模型名和供应商变更无需重启 Hermes。DeepSeek/OpenAI 走 OpenAI
兼容转发；Claude/Anthropic 由模型网关在 OpenAI Chat Completions 风格请求和
Anthropic Messages API 之间做协议转换。

从项目根目录运行脚本，先构建无网络测试镜像，再启动只读 Hermes、
Fixer Hermes、Model Gateway 与 Sandbox Runner：

```bash
./scripts/start_dependencies.sh
```

Hermes 使用官方 `nousresearch/hermes-agent` 镜像。测试阶段可使用 `latest`，形成可重复发布版本前必须把 `HERMES_IMAGE` 固定到经过验证的版本或 Digest。

Sandbox Runner 是唯一挂载 Docker Socket 的服务，因此其进程具备创建容器所需权限；Runner 根文件系统为只读。Hermes 和 LangGraph 均不挂载 Docker Socket，实际测试容器以 `65534:65534`、无网络、只读根文件系统、删除全部 Linux Capability 的方式运行。

两个 Hermes 服务使用相同的 Agent 配置和共享的生成 Skill 卷，但权限不同：

- `hermes-readonly`：宿主端口 `8642`，工作区以 `ro` 挂载，供分诊、调查主管、
  Investigator、修复主管和 Reviewer 使用。
- `hermes-fixer`：宿主端口 `8643`，工作区以 `rw` 挂载，供代码 Fixer 和测试工程师
  使用。`HERMES_WRITE_SAFE_ROOT=/workspace-data` 允许标准文件工具操作隔离工作区。

默认 `bugfix-python-test:0.1.0` 镜像预装 pytest。后续支持带项目依赖的真实仓库时，应按项目配置选择经过审核的预构建镜像，不能在无网络 Sandbox 中临时下载依赖。

### 4.2 切换后端到真实模式

编辑 `backend/.env`：

```text
BUGFIX_AGENT_RUNTIME=hermes
BUGFIX_TEST_RUNNER=sandbox_http
BUGFIX_HERMES_BASE_URL=http://127.0.0.1:8642
BUGFIX_HERMES_FIXER_BASE_URL=http://127.0.0.1:8643
BUGFIX_HERMES_API_KEY=<与 Compose 相同>
BUGFIX_HERMES_MODEL=bugfix-shared
BUGFIX_MODEL_GATEWAY_BASE_URL=http://127.0.0.1:8088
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
→ observe_skills
→ human_approval
→ deliver
```

调查子图内部：

```text
supervisor_agent
→ investigator_agent × N
```

修复子图内部：

```text
begin_iteration
→ repair_supervisor_agent
→ fixer_agent
→ test_engineer_agent
→ aggregate_repair
```

验证子图内部：

```text
run_tests
→ reviewer_agent || test_reviewer_agent
→ aggregate_reviews
→ quality_gate
```

失败返工：

```text
validation
→ repair
→ validation
```

Hermes 长任务状态会作为 Custom Stream Event 写入当前节点，包括远端 Run ID 和状态变化。节点输入输出、Prompt、工具调用和耗时由 LangSmith Trace 记录。

Hermes Runs API 当前没有提供平台可依赖的逐请求工具强制白名单。因此平台使用独立容器
形成权限边界，并在所有只读 Agent 前后计算完整工作区指纹。质量门禁比较代码工程师
与测试工程师联合声明的 `changed_files` 和平台检测到的真实集合，并检查敏感文件、
Patch 大小、测试文件、沙箱结果和 Reviewer 法定人数。

可在 `backend/.env` 调整门禁和重试：

```text
BUGFIX_MIN_VALIDATION_REVIEWERS=2
BUGFIX_MAX_CHANGED_FILES=50
BUGFIX_MAX_PATCH_BYTES=500000
BUGFIX_REQUIRE_TEST_CHANGES=true
BUGFIX_RETRY_MAX_ATTEMPTS=3
BUGFIX_RETRY_INITIAL_DELAY_SECONDS=1
BUGFIX_RETRY_MAX_DELAY_SECONDS=15
```

每个 Agent Spec 也可以使用 `retry` 字段覆盖平台默认值。重试事件在 Studio 的 Custom
Stream 中显示为 `retry_scheduled`。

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
conda activate bugfix_agent_platform
./scripts/doctor.sh
./scripts/check.sh
```

等价于：

```bash
ruff check backend/src backend/tests
mypy backend/src
pytest backend/tests
docker compose -f deploy/compose/compose.yaml config
```

## 8. Skill 隔离

- 项目 Skill：`backend/skills/project/`，挂载到 `/opt/bugfix/skills/project:ro`。
- Hermes 写入域生成 Skill：`backend/.runtime/hermes-generated-skills/`，挂载到
  fixer/test_engineer 所在 Hermes 服务的 `/opt/data/skills/`，可自主创建和修改。
- Hermes 只读域 Skill：`backend/.runtime/hermes-readonly-skills/`，默认保持空目录，
  避免 triage/supervisor/investigator/reviewer 加载大量无关生成 Skill。
- 如果该目录出现官方 bundled skills，启动脚本会移动到
  `backend/.runtime/hermes-readonly-skills-backups/`。只读域节点依赖平台注入的
  workspace snapshot，而不是 Hermes Skill 或自主工具探索。
- `skills.write_approval=false`，不要求人工批准生成 Skill。

Trace 会保留 `agent_id`、Prompt 和运行信息；若后续确需让某个只读 Agent 使用
generated skill，应先做按角色白名单或检索式注入，不能再把完整生成目录直接挂入
readonly 服务。
