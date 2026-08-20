# 开发计划

文档状态：Draft  
版本：0.2  
日期：2026-07-23

## 1. 原则

- 文档评审通过后才开始编码。
- 每个里程碑必须有可运行结果和自动化测试。
- 先使用 Fake Runtime 验证图，再接 Hermes。
- 先建立隔离和审计，再允许 Agent 修改代码。
- 第一阶段不开发前端。
- GitLab 只定义端口和 Contract Test，不连接真实服务。

## 2. 里程碑

### M0：需求与架构确认

交付：

- 需求规格。
- 总体架构。
- Hermes 集成设计。
- 部署设计。
- 开发计划。
- ADR 与待确认事项。

退出条件：

- 所有阻塞问题得到选择。
- 第一阶段验收范围冻结。

### M1：工程骨架

交付：

- Python `src/` 项目结构。
- `pyproject.toml` 与依赖锁。
- `langgraph.json`。
- 配置加载和日志基础设施。
- Domain 模型与 Application Ports。
- Fake Adapter。
- 测试目录和质量检查。

退出条件：

- 包可安装。
- 单元测试可执行。
- 无真实 Agent 调用。

### M2：LangGraph 工作流骨架

交付：

- 父图和五个子图。
- Typed State。
- 动态 `Send` 调查派发。
- Reducer。
- 返工循环。
- `interrupt()` 人工审批。
- Fake Runtime 端到端运行。
- Studio 能显示完整路径。

退出条件：

- Happy Path、返工、人工补充和重试耗尽均可复现。
- 图拓扑文件保持轻量。

### M3：Hermes Runtime

进入条件：

- 已确定 DeepSeek 默认模型名。
- 已提供可用于联调的 `DEEPSEEK_API_KEY`。
- 已验证所选模型满足 Hermes 至少 64K 上下文要求。

交付：

- Hermes API Server Docker 镜像/服务。
- `HermesHttpRuntime`。
- Runs API、SSE、Stop、Health 和错误映射。
- Agent Spec。
- Prompt 模板。
- 输出 Schema 验证。
- Runtime Contract Test。

退出条件：

- 至少四种 Agent 角色通过 Hermes 执行。
- Runtime 可被 Fake Adapter 替换。
- Hermes Provider/模型不写死在节点代码中。
- 共享 Profile 下的分诊、调查、修复和审查产物可在 Trace 中明确区分。

### M4：Skill 隔离与学习

当前状态：第一版观测能力已完成，后续继续增强 Hermes Skill 复用证据。

交付：

- 项目 Skill 只读目录。
- Hermes 生成 Skill 独立 Volume。
- `skills.write_approval=false`。
- Skill 事件和 Hash 记录。
- Skill 冲突告警。
- Profile/Skill 备份说明。
- 前端运行详情展示 Skill 学习摘要。

退出条件：

- Hermes 可以自主生成 Skill。
- 项目 Skill 文件在所有测试中保持不变。
- 重启服务后生成 Skill 仍存在。
- 运行详情能看到 generated skill 新增、修改、删除和冲突告警。

说明：

- M4 不依赖业务数据库，Skill 事件和 Hash 记录第一阶段可先落本地 Artifact/Run 输出，
  保证效果可见和可测试。
- 后续需要跨 Run 长期查询、审计和报表时，再接入持久化数据库。数据库优先选择
  PostgreSQL；现阶段不接入 MySQL/PostgreSQL，避免阻塞 Skill 效果验证。
- 第一版观测是文件层面的确定性证据；下一步需要从 Hermes 事件、Prompt 上下文或工具
  调用记录中补充“本轮实际复用了哪个 Skill”的证据。

### M5：Workspace 与 Docker Sandbox

进入条件：

- 已确认 Sandbox Runner 方案。
- 已确认 `LOCAL_PROJECTS_ROOT` 的宿主机挂载策略。

交付：

- `LocalDirectoryRepositoryProvider`。
- Workspace Manager。
- 源项目只读复制。
- 每 Run 隔离工作区。
- 测试执行器。
- Diff/Patch 和 Artifact。
- 取消、超时和清理。

退出条件：

- Agent 无法修改源目录。
- 两个并发 Run 不互相影响。
- 测试日志和产物可从 Trace 定位。

### M6：真实 Bug 样例

当前状态：第一版已完成。

交付：

- 至少三个 Python 样例项目/场景。
- 成功修复。
- 测试失败返工。
- 信息不足转人工。
- Reviewer 拒绝。
- 人工批准。
- Skill 二次复用对比。

退出条件：

- 满足需求文档第一阶段验收标准。
- 输出测试总结。

说明：

- 当前已有 `division_bug`、`slug_normalizer`、`price_cart` 和
  `ambiguous_stats_bug` 四个样例项目。
- `backend/tests/test_m6_samples.py` 覆盖 Happy Path、测试失败返工、信息补充、
  Reviewer 拒绝返工和人工批准后的产物生成。
- M6 自动化验收默认使用 Fake Runtime，避免受模型网络和 Key 影响；真实 Hermes 验证可
  复用同一批样例输入。

### M7：GitLab 接口预留

交付：

- `SourceControlProvider`。
- `CiProvider`。
- GitLab 数据模型。
- Fake GitLab Adapter。
- Contract Test。
- 第二阶段实施文档。

退出条件：

- 工作流不需要了解 GitLab API 细节。
- 后续加入真实 Adapter 不修改领域模型和主流程。

### M6.5：多智能体修复、验证与统一容错

交付：

- Repair Supervisor、Code Fixer、Test Engineer 顺序协作子图。
- Code Reviewer、Test Reviewer 并行审查和确定性聚合。
- 可配置的质量门禁报告。
- AgentRuntime/TestRunner 统一重试装饰器。
- 暂时性/永久性错误分类和重试耗尽异常。
- Studio 可见的重试事件与每项门禁结果。

退出条件：

- 写入 Agent 不并发修改同一工作区。
- 任一 Reviewer 拒绝都会携带反馈返回完整 Repair Team。
- 敏感文件、空 Patch、未声明变更或审查人数不足会阻止交付。
- 自动化测试覆盖重试成功、重试耗尽和多 Agent 返工。

## 3. 测试金字塔

### 单元测试

- Domain 规则。
- 路由。
- Prompt 渲染。
- Schema 校验。
- 错误分类。
- Skill 路径策略。

### 合约测试

- AgentRuntime。
- RepositoryProvider。
- TestRunner。
- SourceControlProvider。
- CiProvider。

### 集成测试

- Hermes Stub/真实测试环境。
- Docker Sandbox。
- PostgreSQL Checkpoint（后续正式持久化阶段启用；当前不阻塞 M4/M6 验证）。
- Interrupt 恢复。
- LangSmith Trace 标签。

### 端到端测试

- 输入本地目录。
- Hermes 修改副本。
- 测试和审查。
- 返工。
- 人工批准。
- 最终 Artifact。

## 4. 代码质量门禁

- Format。
- Lint。
- Type Check。
- Unit/Contract Test。
- 图拓扑快照。
- Prompt Schema Test。
- Docker Build。
- Secret Scan。
- Dependency Vulnerability Scan。

## 5. 初步风险顺序

1. DeepSeek V4 具体模型与 Hermes 的工具调用、Thinking Mode 和结构化输出兼容性尚未验证。
2. 共享 Hermes Profile 可能产生跨角色记忆和 Skill 污染。
3. Tracing 上传数据的公司合规未确认。
4. Docker 内再创建每 Run Sandbox 的实现方式未确定。
5. 当前没有 Standalone Agent Server License，测试服务器正式部署路径暂不完整。
6. 第一阶段仅支持 Python，其他 App 技术栈需要后续扩展 Sandbox 和项目 Skill。

## 6. 编码开始条件

以下事项确认后可以进入 M1：

- 本文档集合通过评审。
- 第一阶段范围和验收标准得到确认。

Sandbox、目录挂载、具体 DeepSeek 模型和 API Key 不阻塞 M1/M2 的工程骨架与 Fake Runtime 工作，但必须在对应里程碑开始前确认。

以下事项已经确认：

- 无 Agent Server License时采用 `langgraph dev + Studio`，不作为生产部署。
- Hermes Provider 为 DeepSeek。
- 第一阶段只支持 Python。
- 第一阶段按只读 Agent 与 Fixer 拆分两个 Hermes 权限域，接口支持继续拆分。
- 样例阶段开启 LangSmith Tracing；真实业务数据接入前另行完成合规确认。
