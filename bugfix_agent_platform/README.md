# BugFix Agent Platform

基于 LangGraph、LangSmith Studio 与 Hermes Agent 的多智能体 Bug 自动修复测试版。

当前版本已经实现：

- LangGraph 父图与分诊、调查、修复、验证子图。
- 主管 Agent 使用 `Send` 动态分发多个 Investigator。
- 修复主管、代码工程师和测试工程师组成顺序协作的 Repair Team。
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
- 项目 Skill 只读挂载，Hermes 生成 Skill 独立持久化。
- LangSmith Studio 官方工作流可视化，不开发自有前端。

## 快速验证

```bash
conda activate bugfix_agent_platform
python -m pip install -e './backend[dev,sandbox]'
./scripts/doctor.sh
./scripts/check.sh
```

首次创建环境也可直接使用项目根目录的 `environment.yml`：

```bash
conda env create -f environment.yml
```

启动开发态 Agent Server：

```bash
./scripts/start_dev.sh
```

随后打开 [LangSmith Studio](https://smith.langchain.com/studio/) 连接本地服务。
完整的 Fake 与 Hermes 运行步骤见[运行手册](docs/07-running.md)。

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
- 分诊、主管、调查和 Reviewer 使用只读 Hermes；代码工程师和测试工程师使用可写
  Hermes，生成 Skill 使用共享独立卷。
- 当前没有 Standalone Agent Server License，因此 `langgraph dev` 仅用于开发与验收。
- GitLab、分支、MR、CI 和自动合并目前只有架构端口预留，尚未连接真实 GitLab。
