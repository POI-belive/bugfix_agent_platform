# BugFix Agent Platform

基于 LangGraph、LangSmith Studio 与 Hermes Agent 的多智能体 Bug 自动修复测试版。

当前版本已经实现：

- LangGraph 父图与分诊、调查、修复、验证子图。
- 主管 Agent 使用 `Send` 动态分发多个 Investigator。
- 测试与独立 Reviewer 并行执行。
- 测试失败、审查失败和人工拒绝后的真实返工循环。
- 信息补充与最终 Patch 审批两类 `interrupt()`。
- Agent Spec、中文 Prompt、输出 Schema 与工作流代码分离。
- Fake Runtime 和 Hermes Runs API Runtime 可配置替换。
- `LOCAL_PROJECTS_ROOT` 白名单与每 Run 隔离工作区。
- 独立 Docker Sandbox Runner。
- 项目 Skill 只读挂载，Hermes 生成 Skill 独立持久化。
- LangSmith Studio 官方工作流可视化，不开发自有前端。

## 快速验证

```bash
cd backend
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev,sandbox]'
cp .env.example .env
.venv/bin/ruff check src tests
.venv/bin/mypy src
.venv/bin/pytest
```

项目已提供 `uv.lock`。安装了 uv 的环境可改用：

```bash
cd backend
uv sync --all-extras --locked
```

启动开发态 Agent Server：

```bash
cd backend
.venv/bin/langgraph dev --no-browser
```

随后打开 [LangSmith Studio](https://smith.langchain.com/studio/) 连接本地服务。
完整的 Fake 与 Hermes 运行步骤见[运行手册](docs/07-running.md)。

## 目录

```text
bugfix_agent_platform/
├── backend/                 # Python、LangGraph、Runtime 与 Sandbox 服务
├── deploy/                  # Hermes 与 Sandbox Runner 的 Compose/Docker 配置
├── docs/                    # 需求、架构、部署与运行文档
├── sample_projects/python/  # 受控 Python Bug 样例
├── skills/project/          # 团队维护、只读的项目 Skill
└── scripts/                 # 开发检查脚本
```

## 文档索引

1. [需求规格说明](docs/01-requirements.md)
2. [总体技术架构](docs/02-architecture.md)
3. [Hermes Agent 集成设计](docs/03-hermes-integration.md)
4. [部署与运行设计](docs/04-deployment.md)
5. [开发计划](docs/05-development-plan.md)
6. [架构决策与待确认事项](docs/06-decisions-and-open-questions.md)
7. [运行与验证手册](docs/07-running.md)

## 当前边界

- 第一阶段只支持白名单目录中的 Python 项目。
- 默认模型为 `deepseek-v4-pro`，`deepseek-v4-flash` 用于后续成本对照。
- 所有专业 Agent 首期共用 `bugfix-shared` Hermes Profile。
- 当前没有 Standalone Agent Server License，因此 `langgraph dev` 仅用于开发与验收。
- GitLab、分支、MR、CI 和自动合并目前只有架构端口预留，尚未连接真实 GitLab。
