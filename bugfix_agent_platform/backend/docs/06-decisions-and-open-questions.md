# 架构决策与待确认事项

文档状态：Draft  
版本：0.2  
日期：2026-07-23

## 1. 已确认决策

### ADR-001：低耦合、高内聚

状态：Accepted

工作流、节点、Agent、Prompt、工具和基础设施分离。通过 Port/Adapter 和依赖注入连接。

### ADR-002：LangGraph 为唯一编排控制面

状态：Accepted

Hermes 不接管父流程和节点路由。多 Agent 协作在 LangGraph 中明确建模。

### ADR-003：使用 LangSmith Studio

状态：Accepted

第一阶段不开发自有前端。使用官方 Studio 进行图形化、运行、调试和人工中断。

### ADR-004：开启 LangSmith Tracing

状态：Accepted，待数据合规确认

需求方希望上传轨迹，以长期查看执行状态、节点输入输出、错误和运行历史。

### ADR-005：Hermes 为首选 Agent Runtime

状态：Accepted

通过 HTTP API 集成。Codex CLI 仅保留可选 Adapter 位置。

### ADR-006：Skill 目录隔离

状态：Accepted

- 项目 Skill：版本控制、只读。
- Hermes 生成 Skill：独立 Profile 数据目录和可写 Volume。
- 不启用 Hermes Skill 写入审批。

### ADR-007：第一阶段本地项目，目标架构面向 GitLab

状态：Accepted

第一阶段不实现 GitLab API，但保留 Repository、SourceControl 和 CI 端口。

### ADR-008：容器化

状态：Accepted

项目依赖、Hermes、数据库、Redis 和执行沙箱均按 Docker 设计。

### ADR-009：单用户

状态：Accepted

第一阶段不开发用户、角色和权限系统。

### ADR-010：无 Standalone License 的开发路径

状态：Accepted

当前没有 `LANGGRAPH_CLOUD_LICENSE_KEY`。第一阶段使用 `langgraph dev + LangSmith Studio` 完成开发、图调试和验收；不把该开发服务器描述为测试服务器或生产环境的正式部署。

### ADR-011：Model Gateway 支持多模型 Provider

状态：Accepted

Hermes 固定调用内部 Model Gateway，不直接持有真实第三方模型 Key。网关从
`backend/.runtime/model-gateway/config.json` 热读取 `provider`、`api_key`、
`base_url`、默认模型名和供应商扩展参数，再转发到上游模型。

当前支持：

- `deepseek`：OpenAI Chat Completions 兼容协议。
- `openai`：OpenAI Chat Completions 协议。
- `anthropic`：网关把 OpenAI Chat Completions 风格请求转换为 Anthropic
  Messages API，并把响应转换回 OpenAI 风格，降低 Hermes 和业务节点改造成本。

DeepSeek 仍是首个默认 Provider，但不再是唯一可用 Provider。具体模型需经过工具
调用、结构化输出、代码修改和稳定性评测后固定。

### ADR-012：按写权限拆分 Hermes Runtime

状态：Accepted

非 Fixer Agent 进入只读工作区容器，Fixer 进入独立可写容器；Agent Spec、Prompt、Schema 和 Trace 仍按角色隔离，生成 Skill 使用独立共享卷。

### ADR-013：第一阶段仅支持 Python

状态：Accepted

首批样例、Sandbox 镜像、测试命令识别和项目 Skill 只覆盖 Python 项目。

### ADR-014：独立 Sandbox Runner

状态：Accepted

使用独立 Sandbox Runner 服务为每个测试任务创建受限容器。Hermes 和 LangGraph 不直接获得宿主机 Docker Socket；只有 Runner 服务拥有受控的容器创建权限。

### ADR-015：本地项目根目录白名单

状态：Accepted

通过 `LOCAL_PROJECTS_ROOT` 配置允许读取的宿主机根目录。源项目只读访问，运行前复制到每个 Run 独立的可写 Workspace。

### ADR-016：按 Provider 提供可编辑默认模型

状态：Accepted

模型配置页面按 Provider 提供默认 Base URL 和默认模型名，用户可随时修改。
当前默认值用于本地快速联调，不代表已完成生产验收。模型名、上下文长度、工具调用、
JSON 输出和流式输出能力必须在真实 Bug 修复任务中持续评测。

### ADR-017：写入 Agent 顺序协作

状态：Accepted

Repair Supervisor 先拆分生产代码与测试任务，Code Fixer 和 Test Engineer 顺序执行。
不允许两个可写 Agent 并发操作同一工作区，避免文件覆盖和不可重复的合并结果。

### ADR-018：验证 Agent 并行审查

状态：Accepted

沙箱测试完成后并行运行 Code Reviewer 与 Test Reviewer。审查结果使用 Reducer 按
Reviewer ID 汇总，必须达到配置的法定人数且全部批准。

### ADR-019：确定性门禁高于 Agent 结论

状态：Accepted

Reviewer 批准只是质量门禁的输入之一。文件声明、敏感路径、Patch 大小、测试变更、
沙箱状态和修复计划完整性由平台代码确定性检查，Agent 无权绕过。

### ADR-020：外部调用统一重试

状态：Accepted

重试通过 AgentRuntime/TestRunner 装饰器实现，不写入 LangGraph 节点。只重试 Adapter
明确分类的暂时性错误，使用指数退避并向 Studio/Trace 发出统一事件。

### ADR-021：现阶段暂不接入数据库，后续优先 PostgreSQL

状态：Accepted

当前测试版继续使用 `langgraph dev`、本地文件和 LangSmith Trace 完成开发验证，暂不接入
业务数据库，避免在 M4 Skill 观测、真实样例验收和 GitLab 预留完成前过早增加持久化复杂度。

后续进入正式服务化或需要长期保存 Run、Checkpoint、Artifact 索引、Skill 事件和审计日志时，
优先采用 PostgreSQL，而不是 MySQL。原因：

- PostgreSQL 官方 Docker 镜像成熟，Compose 部署和数据卷持久化简单，适合开发机和服务器保持一致。
- LangGraph / LangSmith / Agent Server 生态对 PostgreSQL 支持更常见，Standalone Agent Server 官方路径也需要 PostgreSQL。
- Agent 运行数据包含大量半结构化字段，例如节点输入输出、质量门禁明细、工具调用、Skill Diff 和错误上下文；PostgreSQL JSONB、索引和事务能力更适合这类数据。
- 后续如需向量检索、全文检索、审计查询或运行分析，PostgreSQL 扩展生态更顺滑。

MySQL 仍作为可选方案保留；如果未来团队运维约束明确要求 MySQL，可通过 Repository/Store
接口替换具体实现，不修改 LangGraph 工作流和领域模型。

## 2. 阻塞问题

### Q-001：Tracing 数据范围

优先级：阻塞真实业务数据接入，不阻塞样例项目

需要确认是否允许上传：

- Bug 原文。
- 源代码片段。
- Prompt。
- 模型输入输出。
- 测试日志。
- Diff。

建议样例阶段全部开启；接入真实项目之前增加 Sanitizer、长度限制和保留策略。

## 3. 非阻塞问题

### Q-002：生成 Skill 生命周期

目前确认不人工限制写入。仍需确定：

- 永久保留还是定期归档。
- 是否允许跨项目共享。
- 是否需要一键清空。
- 是否备份。

建议第一阶段按 Hermes Profile 永久保留，提供运维级备份和清空命令，不提供业务审批。

### Q-003：GitLab 类型

已确认使用 GitLab，后续仍需确认：

- GitLab.com 或公司自建。
- API 版本。
- Token 类型。
- MR 审批规则。
- CI Runner 类型。
- 是否允许机器人账号自动合并。

该问题不阻塞第一阶段。

## 4. 关于“不上传轨迹会怎样”

关闭 LangSmith Tracing 并不等于 Studio 完全不可用：

- Studio 仍可连接本地 Agent Server。
- 当前交互仍可在 Studio 中运行和调试。
- 数据不会作为 LangSmith Trace 上传。

但会失去或削弱：

- LangSmith 中的长期运行历史。
- 跨 Run 搜索和对比。
- Trace 级耗时、错误和工具调用分析。
- 数据集、评测和 Prompt 实验闭环。
- 服务器运行的集中可观测性。

当前选择开启 Tracing，因此必须把敏感数据治理纳入正式设计。
