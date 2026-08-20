# 总体技术架构

文档状态：Draft  
版本：0.2  
日期：2026-07-23

## 1. 架构原则

1. 低耦合、高内聚。
2. 领域模型不依赖基础设施。
3. LangGraph 只负责状态、编排和恢复。
4. Agent Runtime、工具和外部系统均通过端口/适配器接入。
5. 工作流拓扑与节点实现分离。
6. Agent Spec 与 Prompt 从代码中外置。
7. 所有副作用可审计、可取消、尽可能幂等。
8. 第一阶段简单实现，接口按 GitLab 目标架构设计。

## 2. 系统上下文

```mermaid
flowchart LR
    User["研发/审核人员"]
    Studio["LangSmith Studio"]
    AgentServer["LangGraph Agent Server"]
    Workflow["BugFix Workflow"]
    Hermes["Hermes Agent API"]
    Model["模型 API<br/>DeepSeek / OpenAI / Claude"]
    Sandbox["Docker 执行沙箱"]
    Store["PostgreSQL / Redis"]
    Trace["LangSmith Tracing"]
    GitLab["GitLab（第二阶段）"]

    User --> Studio
    Studio --> AgentServer
    AgentServer --> Workflow
    Workflow --> Hermes
    Hermes --> Gateway["Model Gateway"]
    Gateway --> Model
    Workflow --> Sandbox
    AgentServer --> Store
    AgentServer --> Trace
    Workflow -.预留.-> GitLab
```

## 3. 逻辑分层

### 3.1 Domain

只包含业务概念和不依赖框架的规则：

- `BugTicket`
- `RepositoryRef`
- `Workspace`
- `AgentAssignment`
- `InvestigationEvidence`
- `PatchArtifact`
- `TestReport`
- `ReviewDecision`
- `ApprovalDecision`
- `RunStatus`

Domain 不导入 LangGraph、FastAPI、Hermes SDK、Docker SDK、数据库驱动或 GitLab SDK。

### 3.2 Application

定义用例和端口：

- 创建 BugFix Run。
- 准备工作区。
- 调用专业 Agent。
- 执行测试。
- 汇总验证。
- 暂停并恢复人工审批。
- 生成最终交付物。

核心端口：

```text
AgentRuntime
WorkspaceProvider
RepositoryProvider
TestRunner
ArtifactStore
SkillCatalog
SourceControlProvider
CiProvider
TracePublisher
```

### 3.3 Workflow

LangGraph 图与状态 Schema：

- 父图负责阶段编排。
- 子图负责阶段内部细节。
- `Send` 负责主管动态派发。
- Reducer 合并并行 Agent 产物。
- `interrupt()` 负责人工审批。
- Checkpoint 负责恢复。

图文件不得包含 HTTP 请求、Shell 命令、Prompt 大段文本或数据库查询。

### 3.4 Infrastructure

实现所有端口：

- Hermes HTTP Runtime。
- Codex CLI Runtime（可选）。
- Fake Runtime。
- Docker Workspace/Sandbox。
- Local Directory Repository。
- GitLab Repository（第二阶段）。
- GitLab CI（第二阶段）。
- 本地产物存储。
- PostgreSQL/Redis。
- LangSmith Trace。

## 4. 工作流结构

```mermaid
flowchart TD
    Start["START"]
    Intake["接收并规范化 Bug"]
    Triage["分诊子图"]
    HumanInfo["补充信息中断"]
    Investigation["调查子图"]
    Repair["修复子图"]
    Validation["验证子图"]
    Rework{"质量门禁"}
    Approval["人工审批中断"]
    Deliver["生成交付物"]
    End["END"]

    Start --> Intake --> Triage
    Triage -->|信息不足/高风险| HumanInfo
    HumanInfo --> Triage
    Triage -->|可处理| Investigation
    Investigation --> RepairSupervisor["修复主管"]
    RepairSupervisor --> CodeFixer["代码工程师"]
    CodeFixer --> TestEngineer["测试工程师"]
    TestEngineer --> Validation
    Validation --> Rework
    Rework -->|测试或审查失败| Repair
    Rework -->|通过| Approval
    Approval -->|拒绝并反馈| Repair
    Approval -->|批准| Deliver --> End
```

### 4.1 父图

父图文件只保留：

- 节点注册。
- 子图注册。
- 边和条件边。
- 阶段级路由。
- Checkpoint/Store 所需配置 Schema。

目标：熟悉 LangGraph 的开发人员应能在数分钟内理解完整拓扑。

### 4.2 子图

- `triage`：信息完整性、风险和处理决定。
- `investigation`：主管规划、动态派发、证据汇总。
- `repair`：修复主管规划，代码工程师和测试工程师顺序写入，最后汇总声明。
- `validation`：先执行沙箱测试，再并行运行代码 Reviewer 和测试 Reviewer，最后聚合
  结论并执行确定性质量门禁。
- `approval`：人工查看 Diff、测试报告并决定批准/拒绝。

## 5. Agent 配置设计

### 5.1 Agent Spec

每个 Agent 使用独立 YAML：

```yaml
id: triage
runtime: hermes
profile: bugfix-shared
prompt:
  system: prompts/triage/system.md
  task: prompts/triage/task.md
output_schema: schemas/triage-result.json
timeout_seconds: 300
retry:
  max_attempts: 2
tools:
  allow:
    - read_file
    - search_files
    - run_tests_readonly
skills:
  include_project: true
  include_generated: true
```

### 5.2 Prompt

- Markdown + Jinja2。
- Prompt 文件包含版本元数据。
- Prompt 输入变量通过显式 Schema 校验。
- Prompt Hash 写入 Trace 和 AgentResult。
- Studio Assistant Config 可覆盖模型、温度、超时或 Prompt 版本。
- Prompt 变更必须运行最小评测集。

## 6. Agent Runtime 抽象

统一请求：

```text
AgentRequest
├── run_id / thread_id / node_id
├── role
├── workspace
├── prompt
├── output_schema
├── tool_policy
├── skill_policy
├── timeout / retry
└── metadata
```

统一返回：

```text
AgentResult
├── status
├── structured_output
├── raw_output_ref
├── tool_calls
├── artifacts
├── usage
├── attempts
├── provider/model
├── skill_usage
└── error
```

Runtime Adapter：

- `HermesHttpRuntime`：第一阶段主实现。
- `CodexCliRuntime`：可选兼容实现。
- `OpenAICompatibleRuntime`：未来直接调用模型。
- `FakeRuntime`：测试图路由和异常路径。

第一阶段由 `RoleRoutingAgentRuntime` 按 Agent ID 路由：Fixer 进入可写 Hermes，其余角色进入只读 Hermes。后续继续按角色或模型拆分端点时，不需要修改节点或工作流。

当前可写角色为 `fixer` 和 `test_engineer`；其余 Agent 全部进入只读 Hermes。
`RetryingAgentRuntime` 和 `RetryingTestRunner` 作为装饰器统一提供错误分类、最大尝试次数、
指数退避和重试事件，具体节点不编写重复的重试循环。

## 6.1 确定性质量门禁

模型审查之外，平台固定检查：

- Fixer/Test Engineer 声明的文件与真实变更一致。
- Patch 非空且不超过大小限制。
- 变更文件数不超过上限。
- `.env`、私钥、证书和 secrets 目录未被修改。
- 按策略要求存在回归测试文件变更。
- 沙箱退出码为 0、未超时且报告通过。
- Reviewer 数量达到法定人数，且全部批准。
- 修复计划包含测试任务和验收标准。

每项检查写入 `quality_gate_report.checks`，Studio 可以直接显示具体失败项。

## 7. 建议项目结构

```text
bugfix_agent_platform/
├── backend/
│   ├── docs/
│   ├── environment.yml
│   ├── langgraph.json
│   ├── pyproject.toml
│   ├── sample_projects/
│   │   └── python/
│   ├── skills/
│   │   └── project/           # 版本控制、容器内只读
│   ├── src/bugfix_platform/
│   │   ├── domain/
│   │   ├── application/
│   │   │   ├── ports/
│   │   │   └── services/
│   │   ├── workflows/
│   │   │   └── bugfix/
│   │   │       ├── graph.py
│   │   │       ├── state.py
│   │   │       ├── routes.py
│   │   │       └── subgraphs/
│   │   ├── nodes/
│   │   ├── agents/
│   │   │   ├── specs/
│   │   │   ├── prompts/
│   │   │   ├── schemas/
│   │   │   └── adapters/
│   │   ├── tools/
│   │   └── infrastructure/
│   └── tests/
├── frontend/
│   ├── docs/
│   ├── src/
│   └── tests/
├── deploy/
│   ├── compose/
│   └── docker/
└── scripts/
```

前端和后端采用同仓分包结构：依赖、源码、测试和文档按包隔离；`deploy/`
保留在根目录，作为跨服务部署层。

## 8. 状态与持久化

建议 State 只存放可序列化业务状态和 Artifact 引用，不存大段日志或完整代码：

```text
BugFixState
├── input
├── workspace_ref
├── triage
├── investigation_plan
├── investigation_results
├── patch_ref
├── test_report_ref
├── review
├── iteration
├── approval
├── final_status
└── diagnostics
```

大对象进入 Artifact Store；State 只保存路径、Hash、大小和媒体类型。

## 9. 可视化与追踪

### 9.1 Studio

第一阶段使用 Studio Graph Mode：

- `langgraph.json` 注册主图。
- `langgraph dev` 启动本地 Agent Server。
- Studio 连接 Agent Server。
- 使用 Thread 和 Run 执行测试。
- 人工审批通过 Studio 的 Interrupt 面板完成。

当前没有 `LANGGRAPH_CLOUD_LICENSE_KEY`，因此第一阶段明确采用上述开发态路径。正式 Docker Agent Server、PostgreSQL 和 Redis 的完整部署在取得 License 后启用。

### 9.2 Tracing

确认开启 `LANGSMITH_TRACING=true` 后，运行轨迹会上传到 LangSmith，包括配置允许记录的：

- Prompt 和模型输入输出。
- 节点输入输出。
- 工具调用及结果。
- 错误、重试和耗时。

需要在实施前确认公司是否允许 Bug 内容、代码片段和测试日志离开本机，以及 LangSmith 项目保留策略。

## 10. GitLab 预留接口

第一阶段只实现 `LocalDirectoryRepositoryProvider`。接口从一开始包含：

```text
prepare_workspace()
create_branch()
get_diff()
commit()
push()
create_merge_request()
get_pipeline_status()
merge_after_approval()
```

未支持的方法在第一阶段返回明确的 `CapabilityNotSupported`，不在节点中使用条件判断识别 GitLab。

## 11. 测试策略

- Domain 单元测试。
- 图拓扑快照测试。
- 路由表测试。
- Runtime Contract Test。
- Hermes HTTP Stub/Mock 测试。
- Docker Sandbox 集成测试。
- Checkpoint/Interrupt 恢复测试。
- 并行节点失败与 Pending Write 测试。
- Prompt Schema/快照测试。
- Skill 隔离测试。
- Python 样例仓库端到端测试。

## 12. 自动流程耗时预算

测试版要求一次常规自动修复流程尽量控制在 20 分钟以内。平台采用“职责边界 + 分层测试”
的方式控制耗时：

- `supervisor` 只负责生成 1 到 2 个有边界的调查任务，默认不做全仓影响面审计。
- `supervisor` 和 `investigator` 使用平台预扫描的工作区快照，不直接调用 Hermes 文件/测试工具。
- `investigator` 只基于快照输出根因假设、证据和测试缺口；完整测试不在调查阶段执行。
- `repair_supervisor` 和 `fixer` 使用平台预扫描的工作区快照；`fixer` 只保留 `edit_file`
  权限，避免在修复阶段再次搜索、读取 Skill 或运行测试。
- `fixer` 只做生产代码的最小修复，不运行完整测试，不修改测试文件。
- `test_engineer` 只补充与当前 Bug 直接相关的回归测试，不改生产代码。
- `validation` 先执行修复团队建议的定向测试，失败则立即返工；定向测试通过后再执行完整门禁测试。
- `reviewer` 和 `test_reviewer` 只基于平台提供的 Diff、测试报告和调查结果审查，不再访问工作区。

默认预算：

| 阶段 | 默认预算 |
| --- | ---: |
| triage | 180s |
| supervisor | 90s |
| investigator | 90s |
| repair_supervisor | 90s |
| fixer | 180s |
| test_engineer | 300s |
| targeted validation test | 90s |
| full validation test | 300s |
| reviewer | 180s |
| test_reviewer | 180s |

## 13. 官方参考

- [LangGraph 应用结构](https://docs.langchain.com/oss/python/langgraph/application-structure)
- [LangSmith Studio](https://docs.langchain.com/langsmith/studio)
- [LangGraph Interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)
- [LangGraph Persistence](https://docs.langchain.com/oss/python/langgraph/persistence)
- [Agent Server](https://docs.langchain.com/langsmith/agent-server)
