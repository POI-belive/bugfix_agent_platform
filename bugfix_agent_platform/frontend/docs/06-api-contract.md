# 前后端接口契约

文档状态：已确认并实施  
版本：0.1  
日期：2026-07-29

## 1. 原则

1. LangGraph 的 Thread、Run、State、Graph 和 Stream 优先使用官方 SDK。
2. 平台业务数据使用 `/platform/api/v1` 自定义路由。
3. 前端页面不直接读取后端文件系统路径。
4. 所有时间使用 ISO 8601 UTC，前端按用户时区显示。
5. 所有平台错误使用统一错误结构。
6. 接口返回结构通过 OpenAPI 和前端 Zod Schema 双重约束。

## 2. LangGraph 官方接口

通过 `@langchain/langgraph-sdk` 使用：

- Assistant 搜索和读取。
- Assistant Graph 与 Schema。
- Thread 创建、搜索和读取。
- Thread State 与 History。
- Run 创建、流式执行、读取和取消。
- Interrupt Resume。

前端通过 Adapter 包装 SDK，不在页面组件中散落 SDK 调用。

## 3. 平台自定义接口

### 3.1 获取项目列表

`GET /platform/api/v1/projects`

响应：

```json
{
  "items": [
    {
      "id": "division_bug",
      "label": "Python 除零错误样例",
      "relative_path": "division_bug",
      "language": "python",
      "default_test_command": ["python", "-m", "pytest", "-q"]
    }
  ]
}
```

后端只返回 `LOCAL_PROJECTS_ROOT` 白名单内项目，不返回任意宿主机目录。

### 3.2 获取工作流 UI 定义

`GET /platform/api/v1/workflows/{workflow_id}/ui-definition`

响应：

```json
{
  "workflow_id": "bugfix",
  "graph_version": "sha256:...",
  "nodes": {
    "repair": {
      "label": "修复",
      "kind": "subgraph",
      "description": "修复主管、代码工程师和测试工程师协作"
    },
    "fixer_agent": {
      "label": "代码工程师",
      "kind": "executor_agent",
      "agent_id": "fixer",
      "input_keys": ["bug", "repair_plan", "validation_feedback"],
      "output_keys": ["code_repair"]
    }
  },
  "edges": {
    "validation->repair": {
      "label": "质量门禁未通过",
      "kind": "rework"
    }
  }
}
```

### 3.3 获取业务运行列表

首版直接使用官方 `threads.search`，不重复实现该自定义接口。以下契约保留给未来需要
服务端聚合、分页或多工作流过滤时使用。

`GET /platform/api/v1/runs`

查询：

- `status`
- `project`
- `q`
- `cursor`
- `limit`

响应只返回列表需要的摘要，不返回完整 State。

### 3.4 获取运行业务详情

首版直接组合官方 `threads.get`、`threads.getState` 和 `runs.list`。以下摘要接口为
未来性能优化预留。

`GET /platform/api/v1/runs/{thread_id}/summary`

响应：

- Thread 和最新 Run 标识。
- Bug 摘要。
- 当前阶段。
- 修复轮次。
- 最终状态。
- 当前 Interrupt。
- Artifact 摘要。
- LangSmith Trace URL。

### 3.5 获取 Diff

`GET /platform/api/v1/runs/{business_run_id}/diff`

查询：

- `file`，可选。

响应：

```json
{
  "files": [
    {
      "path": "src/calculator/core.py",
      "status": "modified",
      "additions": 3,
      "deletions": 1,
      "patch": "..."
    }
  ],
  "truncated": false
}
```

### 3.6 获取产物

`GET /platform/api/v1/runs/{business_run_id}/artifacts`

`GET /platform/api/v1/runs/{business_run_id}/artifacts/{artifact_id}`

Artifact ID 由后端生成。前端不能把本地绝对路径直接拼入 URL。

### 3.7 平台健康状态

`GET /platform/api/v1/health`

响应：

```json
{
  "status": "degraded",
  "checked_at": "2026-07-29T10:00:00Z",
  "services": [
    {
      "id": "hermes-readonly",
      "label": "Hermes Readonly",
      "status": "healthy",
      "latency_ms": 18,
      "message": ""
    },
    {
      "id": "sandbox-runner",
      "label": "Sandbox Runner",
      "status": "unhealthy",
      "latency_ms": null,
      "message": "连接超时"
    }
  ]
}
```

## 4. 创建运行

前端表单转换为 LangGraph Input：

```ts
interface CreateBugfixRunInput {
  project_path: string
  bug_title?: string
  bug_description?: string
  reproduction_steps?: string[]
  expected_behavior?: string
  actual_behavior?: string
  risk_override: boolean
  test_command: string[]
}
```

只有 `project_path`、`risk_override` 和 `test_command` 是前端固定提交的字段。
Bug 标题、描述、复现步骤、预期行为和实际行为都是可选线索。字段缺失时，
后端 intake 会生成“待推断的应用问题”占位 Bug 单，交给分诊 Agent 结合项目
代码、测试和项目文档主动推断；证据不足时再通过 `bug_information_required`
中断请求人工补充。

流程：

1. 创建 Thread。
2. 使用 Assistant `bugfix` 启动流式 Run。
3. `streamMode` 使用 `tasks`、`updates`、`custom`。
4. `onRunCreated` 保存 Run ID。
5. `onDisconnect` 设置为 `continue`，避免浏览器临时断线取消真实任务。

## 5. 模型配置

`GET /platform/api/v1/model-config`

返回当前模型配置状态，不返回明文 API Key：

```ts
interface ModelConfig {
  provider: 'deepseek' | 'openai' | 'anthropic'
  api_key_configured: boolean
  api_key_hint: string
  base_url: string
  model: string
  anthropic_version: string
  restart_required: boolean
  restart_command: string
}
```

当前模型网关模式下 `restart_required=false`。字段保留是为了兼容未来调整容器级
配置等仍需重启的场景。

`GET /platform/api/v1/model-providers`

返回前端可选择的模型供应商和默认值：

```ts
interface ModelProviderItem {
  provider: 'deepseek' | 'openai' | 'anthropic'
  label: string
  default_base_url: string
  default_model: string
}
```

`PUT /platform/api/v1/model-config`

```ts
interface ModelConfigUpdate {
  provider: 'deepseek' | 'openai' | 'anthropic'
  api_key?: string
  base_url: string
  model: string
  anthropic_version: string
}
```

空的 `api_key` 表示同供应商下保持原 Key；切换供应商但不传新 Key 时，后端会清空
旧 Key，避免把 OpenAI Key 误用于 Anthropic 等其他供应商。后端会写入
`backend/.runtime/model-gateway/config.json`。Model Gateway 每次转发模型请求前
重新读取该配置，因此 API Key、Base URL 和模型名变更会对后续请求热生效。

Provider 行为：

- `deepseek`、`openai`：按 OpenAI Chat Completions 兼容协议转发。
- `anthropic`：前端和 Hermes 仍使用 OpenAI Chat Completions 风格请求，Model
  Gateway 转换为 Anthropic Messages API，并把响应转换回 OpenAI 风格。

## 6. Interrupt 契约

### 6.1 信息补充

后端现有 `kind = bug_information_required`。

前端表单：

```ts
interface BugInformationResponse {
  additional_description: string
  allow_high_risk: boolean
}
```

### 6.2 Patch 审批

后端现有：

- `kind = patch_approval`
- `kind = patch_approval_correction_required`

前端表单：

```ts
interface PatchApprovalResponse {
  approved: boolean
  feedback: string
}
```

前端通过 SDK 发送：

```ts
{
  command: {
    resume: response
  }
}
```

这段协议只存在于 API Adapter 内。UI 只展示“批准”和“拒绝并返工”。

### 6.3 防止审批过期

提交请求必须绑定：

- `thread_id`
- 最新 `run_id`
- `interrupt_id`

后端或 SDK 返回冲突时，前端重新读取 Thread State，并提示该审批已被处理或已变化。

## 7. 标准平台错误

```ts
interface ApiError {
  code: string
  message: string
  category: 'validation' | 'conflict' | 'network' | 'platform' | 'unknown'
  retryable: boolean
  requestId?: string
  fieldErrors?: Record<string, string[]>
  details?: unknown
}
```

错误消息要适合直接展示，内部堆栈只写日志。

## 7. 节点输入输出映射

UI 元数据为每个节点声明读取哪些 State Key：

| 节点 | 输入 | 输出 |
|---|---|---|
| intake | 用户表单 | bug、workspace、test_command、run_id |
| triage_agent | bug、workspace | triage |
| supervisor_agent | bug、triage、workspace | investigation_plan |
| investigator_agent | bug、investigation_task、workspace | investigation_results |
| repair_supervisor_agent | bug、investigation_results、validation_feedback | repair_plan |
| fixer_agent | bug、repair_plan、validation_feedback、workspace | code_repair |
| test_engineer_agent | bug、repair_plan、code_repair、workspace | test_repair |
| run_tests | workspace、test_command | test_report |
| reviewer_agent | diff、repair、test_report | code review |
| test_reviewer_agent | diff、repair、test_report | test review |
| quality_gate | repair、test_report、reviews、真实 Diff | quality_gate_report |
| human_approval | diff、test、review、gate | approval |

前端从 State History 计算每个节点执行前后的差异，生成节点输入输出快照。为保证准确和
性能，后续可以在后端显式持久化 NodeExecution Envelope。

## 8. 兼容性策略

- 所有响应带 `schema_version` 或 `graph_version`。
- 未识别字段忽略。
- 必填字段缺失时展示兼容性错误。
- UI 元数据缺失的节点使用通用节点渲染器。
- 新的 Interrupt Kind 使用通用只读 JSON 视图，并禁止盲目提交。
