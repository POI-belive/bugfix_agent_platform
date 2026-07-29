# 前端开发计划与验收

文档状态：实施中  
版本：0.1  
日期：2026-07-29

## 1. 开发原则

- 文档和待确认问题评审通过后再开始编码。
- 先建立数据契约和事件归一化，再绘制工作流。
- 先用固定 Fixture 验证 UI，再连接真实 Hermes。
- 每个里程碑都有可运行结果和自动化测试。
- 后端改动遵守现有开发规范和中文注释要求。

## 2. 里程碑

当前首版已完成 F0-F3、F5 主体、F6 主体、F7 和 F8 的容器构建部分。F4 的断线恢复、
F5 的布局持久化以及 F8 的完整自动化 E2E 仍需在下一轮继续加固。

### F0：设计确认

交付：

- 本目录全部设计文档。
- 技术选型。
- 待确认问题结论。

退出条件：

- 明确第一版是只读运行监控还是工作流编辑器。
- 明确布局保存范围。
- 明确主题和目标分辨率。
- 明确第一版页面范围。

### F1：前端工程骨架

交付：

- Vue 3 + TypeScript + Vite。
- Vue Router、Pinia、Query Client。
- Element Plus 主题令牌。
- ESLint、Prettier、vue-tsc、Vitest、Playwright。
- 应用 Shell、路由和错误边界。
- Docker 开发与生产构建基础。

退出条件：

- 一条命令启动前端。
- TypeScript、Lint 和单元测试通过。
- 浅色和深色主题基础完成。

### F2：后端展示契约

交付：

- Agent Server 自定义 FastAPI 路由。
- 项目列表。
- UI Definition。
- 运行摘要。
- Diff 和 Artifact 安全读取。
- 平台健康状态。
- OpenAPI Schema 和后端测试。

退出条件：

- 不通过绝对路径读取 Artifact。
- UI Definition 覆盖全部真实图节点。
- API 错误结构统一。

### F3：运行创建与列表

交付：

- 结构化 Bug 表单。
- 项目选择。
- Thread 和 Run 创建。
- 运行列表与筛选。
- 加载、空和错误状态。

退出条件：

- 用户不写 JSON 即可启动 Fake 和 Hermes Run。
- 表单失败后不丢失输入。

### F4：事件模型与恢复

交付：

- SDK Adapter。
- `tasks + updates + custom` 事件归一化。
- Active Run Store。
- SSE 重连。
- Thread State 和 History 恢复。
- Fixture 事件回放工具。

退出条件：

- 页面刷新后恢复当前节点。
- 断线后运行继续，重连不重复节点。
- 第二轮返工的 iteration 正确。

### F5：工作流画布

交付：

- Vue Flow。
- ELK Worker 自动布局。
- 父图和四个子图。
- 动态 Investigator。
- 状态节点和条件边。
- 拖动、锁定、自动整理、小地图、聚焦当前节点。
- 布局本地持久化。

退出条件：

- 全部测试场景无节点重叠。
- 当前节点和返工路径明确。
- 父图、子图、主管 Agent 和执行 Agent 可区分。

### F6：节点详情与运行诊断

交付：

- 可调整节点详情面板。
- 每类 Agent 的结构化输入输出组件。
- 原始 JSON 高级视图。
- 运行时间线。
- Runtime 重试和平台错误展示。
- 测试、Reviewer、质量门禁和 Diff。

退出条件：

- 任意失败能定位到节点。
- 用户能区分业务未通过和平台错误。
- 大 Diff 不阻塞主线程。

### F7：人工交互

交付：

- 信息补充表单。
- 高风险确认。
- Patch 审批工作台。
- 批准和拒绝返工。
- 审批冲突和重复提交保护。

退出条件：

- 全程不要求输入 JSON。
- 拒绝反馈进入下一轮 `validation_feedback`。
- 页面刷新后仍能处理等待中的 Interrupt。

### F8：集成与容器化

交付：

- 前端 Dockerfile。
- Compose 中的前端服务和反向代理。
- 真实 Hermes E2E。
- README 启动说明。
- 可访问性、性能和浏览器验证。

退出条件：

- Docker 一次启动前端和现有依赖。
- 完成一次成功修复和一次拒绝返工。
- Playwright 核心流程通过。

## 3. 测试策略

### 3.1 单元测试

- Stream Chunk 到 RunEvent 的转换。
- Node 状态归并。
- 轮次归并。
- UI 元数据映射。
- ELK 输入转换。
- 审批表单校验。
- API 错误归一化。

### 3.2 组件测试

- 自定义节点的所有状态。
- 子图展开和收起。
- 节点详情各类输出。
- 信息补充表单。
- Patch 审批。
- 质量门禁检查列表。

### 3.3 端到端测试

- 创建 Fake Run 并完成。
- Hermes Run 实时显示当前节点。
- 测试失败返回 Repair。
- 人工拒绝进入第二轮。
- 平台错误停止在 platform_failure。
- 刷新后恢复 Interrupt。
- 断线重连。

### 3.4 视觉和布局测试

- 1280×800。
- 1440×900。
- 1920×1080。
- 浅色和深色。
- 1、2、4 个 Investigator。
- 所有子图展开。
- 节点详情 400、480、720 像素宽度。

## 4. 质量门禁

前端合并前必须通过：

```text
pnpm lint
pnpm typecheck
pnpm test
pnpm test:e2e
pnpm build
```

同时检查：

- 无 `any` 逃逸，确需使用时有注释说明。
- 无组件直接依赖 LangGraph 原始 Chunk。
- 无 API Key 写入前端。
- 无只靠颜色表达的状态。
- 无未处理的 Loading、Empty、Error 状态。
- 无节点重叠。

## 5. 风险

### 5.1 子图事件命名空间

动态 Agent 和子图事件可能包含 namespace，需要使用 `nodeId + namespace + taskId`
构建执行实例，不能只使用节点名。

### 5.2 运行中的历史恢复

`joinStream` 不保证补发加入前的全部事件。恢复时必须先读取 State、History 和 Run，
再加入实时流。

### 5.3 原始状态过大

不应持续订阅并保存每一步完整 `values`。使用 `updates` 和后端摘要，按需读取 History。

### 5.4 节点详情准确性

仅通过 State Diff 推断输入输出可能受 Reducer 和并行写影响。第一版可用，长期应由
后端输出稳定的 NodeExecution Envelope。

### 5.5 本地 Agent Server 的生产边界

`langgraph dev` 只适用于开发和测试。前端 Docker 化不等于 Agent Server 已具备
生产部署许可和可靠性，生产方案需要单独评估。
