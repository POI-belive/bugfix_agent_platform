# 前端技术架构

文档状态：已确认并实施  
版本：0.1  
日期：2026-07-29

## 1. 架构目标

- 前后端代码和构建流程分离。
- 不把 LangGraph 原始协议泄漏到页面组件。
- 工作流定义、运行状态、布局状态和 UI 元数据分离。
- 支持断线恢复和页面刷新恢复。
- 支持未来 GitLab、CI、MR 和更多工作流。
- 前端模块可以独立测试。

## 2. 技术栈

| 能力 | 选择 | 原因 |
|---|---|---|
| 框架 | Vue 3 | 用户明确要求，Composition API 适合复杂状态 |
| 语言 | TypeScript strict | 约束 LangGraph 状态和事件 |
| 构建 | Vite | 本地开发快，配置简单 |
| 路由 | Vue Router | 运行列表、创建、详情、平台状态 |
| 状态 | Pinia | Vue 官方推荐状态方案，类型推导好 |
| 流程图 | Vue Flow | Vue 原生、自定义节点、嵌套节点、拖动和小地图 |
| 布局 | ELK.js | compound graph、跨层级边、正交布局 |
| UI 组件 | Element Plus | 表单、抽屉、Splitter、表格、树和反馈组件成熟 |
| 图标 | Phosphor Icons Vue | 统一图标语言 |
| SDK | `@langchain/langgraph-sdk` | 官方 Thread、Run、State、Graph 和 Streaming 客户端 |
| Schema | Zod | 校验 API 和事件边界 |
| 请求缓存 | TanStack Query for Vue | 列表、详情、健康状态和失效管理 |
| 单元测试 | Vitest | 与 Vite 集成 |
| 组件测试 | Vue Test Utils | 组件行为 |
| 端到端 | Playwright | 真实浏览器、SSE、审批和画布 |
| 代码质量 | ESLint、Prettier、vue-tsc | 类型和格式检查 |

最终依赖版本在创建 `package.json` 时锁定，并在安装前再次核对兼容性。

## 3. 系统关系

```mermaid
flowchart LR
    Browser["Vue 前端"]
    SDK["LangGraph SDK 适配器"]
    PlatformApi["平台 API 适配器"]
    AgentServer["LangGraph Agent Server"]
    CustomRoutes["自定义平台路由"]
    Graph["BugFix LangGraph"]
    Artifacts["Artifact Store"]
    Hermes["Hermes"]
    Sandbox["Sandbox Runner"]
    LangSmith["LangSmith Trace"]

    Browser --> SDK
    Browser --> PlatformApi
    SDK --> AgentServer
    PlatformApi --> CustomRoutes
    AgentServer --> Graph
    CustomRoutes --> Artifacts
    Graph --> Hermes
    Graph --> Sandbox
    Graph --> LangSmith
```

前端不直接调用 Hermes、DeepSeek 或 Sandbox。

## 4. 后端接入策略

### 4.1 核心 LangGraph 能力

使用官方 SDK：

- 搜索 Assistant。
- 获取图结构和 Schema。
- 创建 Thread。
- 创建并流式执行 Run。
- 获取 Thread State 和 State History。
- 获取 Run 状态。
- 取消 Run。
- 使用 `Command.resume` 恢复 Interrupt。

### 4.2 平台专用能力

使用现有 Agent Server 的自定义 FastAPI 路由：

- 获取允许选择的本地项目。
- 获取工作流 UI 元数据。
- 获取运行列表的业务摘要。
- 安全读取 Patch、Summary 和 Diff。
- 获取平台依赖健康状态。
- 获取 LangSmith Trace URL。

官方 Agent Server 支持在 `langgraph.json` 的 `http.app` 中挂载自定义 FastAPI
应用。本项目采用这一方式，避免再运行一个重复的业务编排服务。

### 4.3 开发代理

Vite 开发服务器：

- `/api/*` 代理到 `http://127.0.0.1:2024/*`，其中 LangGraph SDK 使用 `/api`
  作为基地址，平台接口使用 `/api/platform/*`。

浏览器不保存 DeepSeek、Hermes 或 LangSmith API Key。

## 5. 流式事件策略

前端请求组合 Stream Mode：

- `tasks`：节点开始、结束和失败。
- `updates`：节点完成后的状态增量。
- `custom`：Hermes 进度、Runtime 重试和输出放宽等平台事件。

不默认订阅 `debug`，因为它数据量大且包含大量低层信息。高级调试模式可以按需开启。

```mermaid
flowchart LR
    Tasks["tasks"]
    Updates["updates"]
    Custom["custom"]
    Normalizer["事件归一化器"]
    RunStore["Run Store"]
    Canvas["画布投影"]
    Timeline["时间线投影"]
    Inspector["节点详情投影"]

    Tasks --> Normalizer
    Updates --> Normalizer
    Custom --> Normalizer
    Normalizer --> RunStore
    RunStore --> Canvas
    RunStore --> Timeline
    RunStore --> Inspector
```

## 6. 前端领域模型

### 6.1 WorkflowDefinition

- `workflowId`
- `graphVersion`
- `nodes`
- `edges`
- `subgraphs`
- `inputSchema`
- `uiMetadata`

### 6.2 WorkflowNode

- `id`
- `instanceId`
- `label`
- `kind`
- `role`
- `parentId`
- `agentId`
- `inputKeys`
- `outputKeys`
- `status`
- `attempt`
- `iteration`

`id` 是拓扑节点 ID；`instanceId` 区分动态 Investigator 和不同运行实例。

### 6.3 RunProjection

- `threadId`
- `runId`
- `businessRunId`
- `status`
- `currentNodes`
- `iterations`
- `nodeExecutions`
- `interrupts`
- `state`
- `artifacts`
- `connection`

### 6.4 NodeExecution

- `executionId`
- `nodeId`
- `namespace`
- `status`
- `startedAt`
- `finishedAt`
- `durationMs`
- `attempt`
- `iteration`
- `input`
- `output`
- `progressEvents`
- `error`

## 7. 事件归一化

所有 SDK Chunk 先转换为内部 `RunEvent`：

```ts
type RunEvent =
  | { type: 'node.started'; nodeId: string; executionId: string; at: string }
  | { type: 'node.progress'; nodeId: string; payload: unknown; at: string }
  | { type: 'node.completed'; nodeId: string; output: unknown; at: string }
  | { type: 'node.failed'; nodeId: string; error: PlatformError; at: string }
  | { type: 'run.interrupted'; interrupt: HumanInterrupt; at: string }
  | { type: 'run.completed'; finalState: unknown; at: string }
  | { type: 'connection.changed'; status: ConnectionStatus; at: string }
```

页面组件不得直接判断 LangGraph Chunk 的底层字段。

## 8. 状态管理

建议 Store：

- `workflowDefinitionStore`：图定义、UI 元数据和版本。
- `runListStore`：筛选和实时摘要。
- `activeRunStore`：当前运行投影和事件归并。
- `canvasStore`：展开状态、选中节点、Viewport 和布局。
- `approvalStore`：当前 Interrupt、表单和提交状态。
- `healthStore`：服务健康。
- `preferenceStore`：主题、密度和布局锁定。

服务端数据使用 Query Cache；高频流事件和交互状态使用 Pinia。避免把所有状态塞进一个
Store。

## 9. 推荐目录

```text
frontend/
├── docs/
├── public/
├── src/
│   ├── app/
│   │   ├── router/
│   │   ├── providers/
│   │   └── styles/
│   ├── pages/
│   │   ├── runs/
│   │   ├── run-create/
│   │   ├── run-detail/
│   │   └── platform-health/
│   ├── widgets/
│   │   ├── workflow-canvas/
│   │   ├── node-inspector/
│   │   ├── run-timeline/
│   │   ├── approval-workbench/
│   │   ├── diff-viewer/
│   │   └── quality-gate/
│   ├── features/
│   │   ├── create-run/
│   │   ├── stream-run/
│   │   ├── resume-interrupt/
│   │   ├── cancel-run/
│   │   └── persist-layout/
│   ├── entities/
│   │   ├── workflow/
│   │   ├── run/
│   │   ├── node-execution/
│   │   ├── interrupt/
│   │   └── artifact/
│   └── shared/
│       ├── api/
│       ├── config/
│       ├── lib/
│       ├── types/
│       └── ui/
├── tests/
│   ├── unit/
│   ├── component/
│   └── e2e/
├── index.html
├── package.json
├── tsconfig.json
└── vite.config.ts
```

目录按业务职责组织，不按 `components/`、`utils/` 把所有文件混放。

## 10. 工作流 UI 元数据

LangGraph 的图接口能返回拓扑，但不能表达所有业务展示语义。后端增加独立的声明式
配置，例如：

```yaml
workflow_id: bugfix
version: 1
nodes:
  repair:
    label: 修复
    kind: subgraph
    description: 多智能体完成代码和测试修改
  repair_supervisor_agent:
    label: 修复主管
    kind: supervisor_agent
    agent_id: repair_supervisor
    input_keys:
      - bug
      - investigation_results
      - validation_feedback
    output_keys:
      - repair_plan
```

该配置只影响展示，不改变工作流拓扑。工作流新增节点时，测试应检查是否缺少 UI
元数据。

## 11. 布局架构

- LangGraph Graph 转换为内部图模型。
- UI 元数据补充父子关系和节点尺寸。
- ELK Worker 计算坐标。
- Vue Flow 渲染。
- 用户拖动后只更新 Canvas Store。
- 位置按图版本持久化。

节点状态变化不改变节点尺寸。详情信息放在侧边面板，避免状态更新触发布局抖动。

## 12. 错误边界

- 应用级错误边界：页面无法初始化。
- 画布错误边界：布局或渲染失败时退化为节点列表。
- Widget 错误边界：Diff、JSON 查看器等独立失败不影响审批。
- API 错误归一化：网络、验证、冲突、后端和未知错误。
- Zod 校验失败：记录不兼容字段并展示“数据版本不兼容”。

## 13. 安全

- 不在 Local Storage 存储任何 API Key。
- HTML 和 Markdown 内容默认转义。
- 文件和产物只能通过后端白名单接口读取。
- Diff 查看器不执行代码。
- 日志中的 Secret 字段由后端先脱敏，前端再做字段名兜底遮盖。
- 审批提交带 Thread、Run、Interrupt ID，防止对旧中断误操作。
