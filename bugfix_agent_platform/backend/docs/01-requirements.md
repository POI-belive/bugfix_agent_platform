# 需求规格说明

文档状态：Draft  
版本：0.2  
日期：2026-07-23

## 1. 项目目标

构建一个实际可运行的多智能体 Bug 自动修复测试版。系统接收 Bug 描述和本地项目目录，由 LangGraph 编排多个专业 Agent 完成分诊、调查、修复、测试、审查和人工确认。

第一阶段重点验证：

1. 清晰、可维护、可扩展的工程架构。
2. LangGraph 父图、子图、动态任务分发和返工循环。
3. Hermes Agent 作为主要 Agent Runtime。
4. Agent、模型、Prompt、工具和工作流拓扑可独立替换。
5. LangSmith Studio 中可查看真实执行路径、节点状态、输入输出和 Trace。
6. 本地项目的隔离副本中完成修改和测试，不污染源目录。
7. 为 GitLab、分支、Merge Request、CI 和人工审批预留稳定接口。

第一阶段技术边界：

- 仅支持 Python 项目。
- 模型 Provider 通过内部 Model Gateway 配置，第一阶段支持 DeepSeek、OpenAI 和
  Claude/Anthropic，DeepSeek 作为默认联调供应商。
- 非 Fixer Agent 使用只读 Hermes，Fixer 使用独立可写 Hermes；两个权限域共享隔离的生成 Skill 卷。
- 当前没有 Standalone Agent Server License，使用 `langgraph dev + LangSmith Studio` 进行开发、调试和验收。

## 2. 术语

- **工作流**：LangGraph 编译后的父图及子图。
- **Agent Runtime**：接收 Agent 请求并驱动具体 Agent 执行的运行时，例如 Hermes Agent。
- **Agent Spec**：某个专业 Agent 的角色、Prompt、模型策略、工具权限、超时和输出 Schema。
- **项目 Skill**：随平台源码发布、版本受控、只读加载的团队知识。
- **生成 Skill**：Hermes 在运行过程中自主创建或更新的经验型 Skill。
- **运行工作区**：每个 Bug Run 独立创建的代码副本与产物目录。
- **人工中断**：使用 LangGraph `interrupt()` 暂停并等待批准、拒绝或反馈。

## 3. 第一阶段功能范围

### 3.1 输入

- `LOCAL_PROJECTS_ROOT` 允许范围内的 Python 本地项目路径。
- Bug 标题。
- Bug 详细描述。
- 可选复现步骤、预期结果、实际结果。
- 可选测试命令提示。
- 可选 Agent/模型配置版本。

### 3.2 核心流程

1. 校验输入和本地项目路径。
2. 创建隔离运行工作区。
3. 规范化 Bug 单。
4. 分诊风险与信息完整性。
5. 主管 Agent 生成调查计划。
6. 根据计划动态分发调查 Agent。
7. 汇总根因、证据和修复约束。
8. 修复主管把调查结论拆分为生产代码任务、回归测试任务和验收标准。
9. 代码工程师与测试工程师按顺序修改隔离工作区，避免并发写冲突。
10. 沙箱执行测试后，代码 Reviewer 与测试 Reviewer 并行审查。
11. 确定性质量门禁综合测试、审查法定人数、真实变更、敏感文件和 Patch 策略。
12. 测试与审核通过后触发人工审批中断。
13. 人工批准后将 Run 标记为可交付；第一阶段不推送 Git。

### 3.3 输出

- 修复后的隔离项目目录。
- 代码 Diff/Patch。
- 根因分析。
- 每个 Agent 的结构化产物。
- 测试命令、测试日志和退出码。
- 审查结论。
- 返工次数和路由原因。
- Hermes Skill 使用与新增记录。
- LangSmith Trace/Run 链接或标识。
- 最终状态：成功、等待人工、失败、重试耗尽或取消。

### 3.4 工作流可视化

第一阶段不开发自有前端。使用 LangSmith Studio：

- 展示图结构和实际执行路径。
- 查看父图和子图。
- 查看节点输入、输出和状态。
- 查看 Prompt、工具调用和模型响应。
- 查看 Checkpoint、Thread 和 Run。
- 支持从人工中断恢复。
- 支持调试、回放和时间旅行。

Studio 连接由 `langgraph dev` 启动的本地开发态 Agent Server。它满足第一阶段的图调试和可视化要求，但不是测试服务器或生产环境的正式部署方式。

## 4. 第二阶段预留范围

第一阶段不实现以下能力，但必须在领域接口和数据模型中预留：

- GitLab 仓库读取。
- Access Token/OAuth 凭据。
- Clone、Fetch、Branch 和 Commit。
- 自动创建 Merge Request。
- GitLab CI Pipeline 触发和状态查询。
- MR 人工审核。
- 批准后自动合并。
- Webhook 接收客诉平台和 GitLab 事件。
- 多项目路由和项目级配置。

## 5. 非功能需求

### 5.1 可维护性

- 工作流拓扑文件只描述节点、边、子图和路由。
- 节点函数不得直接依赖 Hermes、GitLab、Docker SDK 或数据库实现。
- Prompt 使用独立 Markdown 模板。
- Agent 配置使用 YAML 或等价声明式配置。
- 运行时通过接口和依赖注入替换。
- 单个模块保持明确职责，禁止重新形成单文件应用。

### 5.2 可替换性

- Hermes 是第一实现，不得成为领域层的直接依赖。
- 保留 Codex CLI、OpenAI-compatible HTTP 和 Fake Runtime Adapter 接口。
- 同一工作流节点可通过配置切换 Runtime、模型和 Prompt 版本。
- 模型 API Key、Base URL、Provider 和具体模型名不得写入节点代码。
- Agent 返回统一的结构化结果和错误分类。

### 5.3 可靠性

- 每个节点有超时、取消、重试和幂等策略。
- Hermes 与 Sandbox 使用统一错误分类、指数退避、重试事件和耗尽异常。
- 长任务持续输出心跳和阶段事件。
- Run 可以通过 Checkpoint 恢复。
- 并行节点失败时必须准确记录失败节点。
- 已成功的并行节点结果不得因兄弟节点失败而丢失。
- 测试和修复产生的副作用必须限制在运行工作区。

### 5.4 安全性

- Hermes API 不直接暴露到公网。
- Hermes 使用 Bearer Token 认证。
- 项目源目录默认只读挂载。
- 项目 Skill 只读挂载。
- Hermes 生成 Skill 使用独立可写卷。
- 模型 API Key、LangSmith Key 和未来 GitLab Token 仅从 Secret/环境变量加载。
- 不在 Trace 中记录密钥。
- Agent 执行命令限制在独立 Docker 沙箱中。

### 5.5 可观测性

- 开启 LangSmith Tracing。
- Trace 至少包含 Run、节点、Prompt 版本、模型/Provider、工具调用、耗时、重试和错误。
- Hermes Runs API 的事件映射为 LangGraph Custom Stream/Event。
- 本地保留原始测试日志和修复产物。
- Trace 与本地产物通过同一 `run_id` 关联。

## 6. 第一阶段验收标准

- 可用一条命令启动所需服务。
- Studio 能连接本地 Agent Server 并显示完整工作流。
- 能对至少三个 Python Bug 样例项目完成运行。
- 至少包含一次测试失败后返回 Fixer 的真实返工路径。
- Hermes 至少承担分诊、调查、修复和审查四种角色。
- 修改任一 Agent Prompt 不需要修改工作流拓扑代码。
- 替换 Agent Runtime 不需要修改节点业务代码。
- 源项目目录在运行前后保持不变。
- Hermes 生成 Skill 不写入项目 Skill 目录。
- 自动化测试覆盖图拓扑、路由、Runtime 合约、沙箱和核心端到端路径。

## 7. 明确不在第一阶段实现

- 自研前端。
- 多用户、角色和权限系统。
- 客诉平台集成。
- GitLab 实际 Clone/Push/MR/CI。
- 自动合并代码。
- Kubernetes 生产部署。
- Hermes Skill 人工审批工作流。
