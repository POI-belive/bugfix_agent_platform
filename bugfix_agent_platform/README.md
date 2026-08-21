# BugFix Agent Platform

基于 LangGraph、Vue 3 与 Hermes Agent 的多智能体 Bug 自动修复测试版。LangSmith
继续负责底层 Trace 调试，自有前端负责日常运行、工作流观察和人工审批。

## 1. 日常启动方式，先看这里

本项目开发态需要同时启动三部分：

1. Docker 依赖：模型网关、Hermes readonly、Hermes fixer、Sandbox Runner。
2. LangGraph 后端：`http://127.0.0.1:2024`。
3. Vue 前端：`http://127.0.0.1:5173`。

请在项目根目录执行：

```bash
cd /Users/zyb/Documents/技术调研/bugfix_agent_platform
conda activate bugfix_agent_platform
```

### 1.1 启动 Docker 依赖

确认 Docker Desktop 已经打开，然后执行：

```bash
./scripts/start_dependencies.sh
```

正常情况下会看到这些容器为 `healthy`：

- `bugfix-agent-platform-model-gateway-1`
- `bugfix-agent-platform-hermes-readonly-1`
- `bugfix-agent-platform-hermes-fixer-1`
- `bugfix-agent-platform-sandbox-runner-1`

### 1.2 启动 LangGraph 后端

另开一个终端，在项目根目录执行：

```bash
cd /Users/zyb/Documents/技术调研/bugfix_agent_platform
conda activate bugfix_agent_platform
./scripts/start_dev.sh
```

后端地址：

- API / Docs: [http://127.0.0.1:2024/docs](http://127.0.0.1:2024/docs)
- 前端会把 `/api` 请求代理到 `http://127.0.0.1:2024`

### 1.3 启动 Vue 前端

再另开一个终端执行：

```bash
cd /Users/zyb/Documents/技术调研/bugfix_agent_platform
cd frontend
pnpm dev
```

前端地址：

- [http://127.0.0.1:5173](http://127.0.0.1:5173)

如果是第一次启动前端，先安装依赖：

```bash
cd /Users/zyb/Documents/技术调研/bugfix_agent_platform/frontend
corepack enable
pnpm install
pnpm dev
```

如果 LangGraph 后端不是 `2024` 端口，可以指定：

```bash
VITE_AGENT_SERVER_URL=http://127.0.0.1:2025 pnpm dev
```

## 2. 启动成功检查

### 2.1 检查 Docker 容器

```bash
docker ps --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'
```

期望看到：

```text
bugfix-agent-platform-model-gateway-1      Up ... (healthy)   127.0.0.1:8088->8088/tcp
bugfix-agent-platform-hermes-readonly-1    Up ... (healthy)   127.0.0.1:8642->8642/tcp
bugfix-agent-platform-hermes-fixer-1       Up ... (healthy)   127.0.0.1:8643->8642/tcp
bugfix-agent-platform-sandbox-runner-1     Up ... (healthy)   127.0.0.1:8090->8090/tcp
```

### 2.2 检查健康端点

```bash
curl http://127.0.0.1:8088/health
curl http://127.0.0.1:8642/health
curl http://127.0.0.1:8643/health
curl http://127.0.0.1:8090/health
curl -I http://127.0.0.1:2024/docs
curl -I http://127.0.0.1:5173
```

端口含义：

| 端口 | 服务 | 说明 |
| --- | --- | --- |
| `5173` | Vue 前端 | 工作流可视化、运行记录、人工审批 |
| `2024` | LangGraph 后端 | 图执行、API、LangGraph docs |
| `8088` | Model Gateway | DeepSeek/OpenAI/Claude 等模型网关 |
| `8642` | Hermes readonly | 分诊、调查、审查等只读 Agent |
| `8643` | Hermes fixer | 代码修复、测试生成等可写 Agent |
| `8090` | Sandbox Runner | Docker 隔离测试执行 |

## 3. 模型 API Key 配置

推荐在前端页面配置模型供应商和 API Key。配置会写入模型网关，支持热更新，一般不需要
重启后端。

如果模型网关显示未配置，打开前端：

```text
http://127.0.0.1:5173
```

在模型配置入口填写：

- Provider：例如 `deepseek`、`openai`、`anthropic`。
- API Key：对应模型供应商的 Key。
- Model：例如 `deepseek-v4-pro` 或你实际可用的模型名。

左下角模型状态为绿色时，表示当前模型配置可用。

## 4. 常见启动问题

### 4.1 前端打不开 `5173`

通常是前端没启动。执行：

```bash
cd /Users/zyb/Documents/技术调研/bugfix_agent_platform/frontend
pnpm dev
```

### 4.2 后端打不开 `2024`

通常是 LangGraph 后端没启动。执行：

```bash
cd /Users/zyb/Documents/技术调研/bugfix_agent_platform
conda activate bugfix_agent_platform
./scripts/start_dev.sh
```

### 4.3 Hermes、模型网关或 Sandbox 不通

通常是 Docker 依赖没启动，或 Docker Desktop 没开。执行：

```bash
cd /Users/zyb/Documents/技术调研/bugfix_agent_platform
./scripts/start_dependencies.sh
```

### 4.4 修改了 `.env`、Compose 或 Hermes 配置后不生效

重新启动依赖和后端：

```bash
cd /Users/zyb/Documents/技术调研/bugfix_agent_platform
./scripts/start_dependencies.sh
conda activate bugfix_agent_platform
./scripts/start_dev.sh
```

### 4.5 前端提示代理错误 `ECONNREFUSED 127.0.0.1:2024`

说明前端已经启动，但后端没有启动。启动后端即可：

```bash
cd /Users/zyb/Documents/技术调研/bugfix_agent_platform
conda activate bugfix_agent_platform
./scripts/start_dev.sh
```

## 5. 首次环境准备

如果 Conda 环境还不存在：

```bash
cd /Users/zyb/Documents/技术调研/bugfix_agent_platform
conda env create -f backend/environment.yml
conda activate bugfix_agent_platform
python -m pip install -e './backend[dev,sandbox]'
```

前端首次安装依赖：

```bash
cd /Users/zyb/Documents/技术调研/bugfix_agent_platform/frontend
corepack enable
pnpm install
```

配置文件：

- 后端配置：`backend/.env`
- Docker/Compose 配置：`deploy/compose/.env`
- Compose 文件：`deploy/compose/compose.yaml`

如果配置文件不存在，可从示例文件复制后填写：

```bash
cp backend/.env.example backend/.env
cp deploy/compose/.env.example deploy/compose/.env
```

## 6. 快速验证与测试

```bash
cd /Users/zyb/Documents/技术调研/bugfix_agent_platform
conda activate bugfix_agent_platform
./scripts/doctor.sh
./scripts/check.sh
```

M6 样例专项验收：

```bash
pytest backend/tests/test_m6_samples.py -q
```

样例说明见 [M6 真实 Bug 样例验收](backend/docs/08-m6-samples.md)。

## 7. 当前版本能力

当前版本已经实现：

- LangGraph 父图与分诊、调查、修复、验证子图。
- 分诊、调查、修复阶段使用平台预扫描的 workspace snapshot，减少 Hermes 自主搜索循环。
- 修复主管、代码工程师和测试工程师组成顺序协作的 Repair Team。
- 代码 Fixer 只保留编辑权限，尽量避免在修复阶段搜索、读取 Skill 或运行测试。
- 沙箱测试后并行执行代码 Reviewer 与测试 Reviewer。
- 确定性质量门禁检查变更声明、敏感文件、Patch 大小、测试变更和审查人数。
- 测试失败、审查失败和人工拒绝后的真实返工循环。
- 信息补充与最终 Patch 审批两类 `interrupt()`。
- Hermes 与 Sandbox 共用错误分类、指数退避和重试耗尽异常。
- Agent Spec、中文 Prompt、输出 Schema 与工作流代码分离。
- Fake Runtime 和 Hermes Runs API Runtime 可配置替换。
- `LOCAL_PROJECTS_ROOT` 白名单与每 Run 隔离工作区。
- 独立 Docker Sandbox Runner。
- 只读 Hermes 与可写 Fixer Hermes 分容器隔离。
- Vue Flow + ELK.js 父子图可视化，节点可拖动且自动避免重叠。
- 节点输入、输出、耗时、错误和自定义进度事件的结构化查看。
- 表单化发起 Bug 修复，不需要手写 LangGraph Input JSON。
- 人工信息补充和 Patch 审批工作台，不需要手写 Interrupt JSON。
- 运行列表、质量门禁摘要、原始 State 调试视图和平台健康检查。
- M6 Python 真实 Bug 样例与自动化验收，覆盖成功修复、返工、人工补充和 Reviewer 拒绝。

完整的 Fake 与 Hermes 运行步骤见 [运行手册](backend/docs/07-running.md)。
LangSmith Studio 仍可用于底层 Trace 排错。

## 8. 使用 Docker 启动前端与依赖

先正常配置 `backend/.env` 与 `deploy/compose/.env`，然后执行：

```bash
docker compose --env-file deploy/compose/.env \
  -f deploy/compose/compose.yaml up -d --build
./scripts/start_dev.sh
```

此方式把 Vue 静态站点、Hermes 和 Sandbox 放入容器；受 LangGraph 开发版许可与热
重载方式影响，Agent Server 第一阶段仍由宿主机 `langgraph dev` 启动。前端容器通过
`host.docker.internal:2024` 访问它。

## 在 Studio 中验证真实多 Agent 工作流

### 1. 配置真实执行模式

确认 `backend/.env` 中包含以下配置：

```dotenv
BUGFIX_AGENT_RUNTIME=hermes
BUGFIX_TEST_RUNNER=sandbox_http
```

修改配置后需要停止当前开发服务，再重新启动依赖和应用：

```bash
./scripts/start_dependencies.sh
./scripts/start_dev.sh
```

### 2. 创建测试运行

打开 LangGraph Studio，选择 `bugfix` 图并创建一个新的 Thread。不要复用旧
Thread，因为旧 Thread 可能保留之前的状态或工作流拓扑。

将下面的 JSON 作为工作流输入：

```json
{
  "project_path": "division_bug",
  "bug_title": "除零错误被静默吞掉",
  "bug_description": "safe_divide(10, 0) 应抛出 ValueError，当前却返回 0，导致调用方把非法输入当成正常结果。",
  "reproduction_steps": [
    "调用 safe_divide(10, 0)",
    "观察函数返回值",
    "当前返回 0"
  ],
  "expected_behavior": "safe_divide(10, 0) 抛出 ValueError",
  "actual_behavior": "safe_divide(10, 0) 返回 0",
  "risk_override": true,
  "test_command": [
    "python",
    "-m",
    "pytest",
    "-q"
  ]
}
```

### 3. 观察节点执行路径

正常情况下，Studio 中应依次看到以下节点：

```text
intake
→ triage
→ investigation
→ aggregate_investigation
→ repair
  → begin_iteration
  → repair_supervisor_agent
  → fixer_agent
  → test_engineer_agent
  → aggregate_repair
→ validation
  → run_tests
  → reviewer_agent || test_reviewer_agent
  → aggregate_reviews
  → quality_gate
→ observe_skills
→ human_approval
```

其中 `reviewer_agent` 和 `test_reviewer_agent` 会并行执行，所以两者在 Studio
中的完成顺序可能不同。

### 4. 处理人工审核

工作流进入 `human_approval` 后，需要在 Studio 的 **Interrupt Response**
输入审核结果，不要把审核结果作为一个新的普通 Input 提交。

审核通过：

```json
{
  "approved": true
}
```

审核拒绝并要求返工：

```json
{
  "approved": false,
  "feedback": "请补充 0、0.0、-0.0 三种除数的参数化回归测试"
}
```

拒绝后，工作流应携带审核意见重新进入修复循环：

```text
repair_supervisor_agent
→ fixer_agent
→ test_engineer_agent
→ validation
```

## 目录

```text
bugfix_agent_platform/
├── backend/                 # Python、LangGraph、Runtime 与 Sandbox 服务
│   ├── docs/                # 后端需求、架构、部署与运行文档
│   ├── sample_projects/     # 受控 Python Bug 样例
│   └── skills/              # 团队维护、只读的项目 Skill
├── frontend/                # Vue 3 运维控制台与前端设计文档
├── deploy/                  # Hermes 与 Sandbox Runner 的 Compose/Docker 配置
└── scripts/                 # 开发检查脚本
```

## 文档索引

1. [需求规格说明](backend/docs/01-requirements.md)
2. [总体技术架构](backend/docs/02-architecture.md)
3. [Hermes Agent 集成设计](backend/docs/03-hermes-integration.md)
4. [部署与运行设计](backend/docs/04-deployment.md)
5. [开发计划](backend/docs/05-development-plan.md)
6. [架构决策与待确认事项](backend/docs/06-decisions-and-open-questions.md)
7. [运行与验证手册](backend/docs/07-running.md)

## 当前边界

- 第一阶段只支持白名单目录中的 Python 项目。
- 默认模型为 `deepseek-v4-pro`，`deepseek-v4-flash` 用于后续成本对照。
- 分诊、主管、调查和 Reviewer 使用只读 Hermes；代码工程师和测试工程师使用可写
  Hermes，生成 Skill 使用共享独立卷。
- 当前没有 Standalone Agent Server License，因此 `langgraph dev` 仅用于开发与验收。
- GitLab、分支、MR、CI 和自动合并目前只有架构端口预留，尚未连接真实 GitLab。
