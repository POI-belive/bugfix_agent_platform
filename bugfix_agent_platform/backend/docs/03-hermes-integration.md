# Hermes Agent 集成设计

文档状态：Draft  
版本：0.2  
日期：2026-07-23

## 1. 定位

Hermes Agent 是 Agent Runtime，不是 LangGraph 的替代品：

- LangGraph 决定何时运行哪个节点、如何路由、何时暂停和如何恢复。
- Hermes 负责在某一节点内进行推理、调用工具、访问 Skill、操作隔离工作区并返回结果。
- 第三方模型只是 Hermes 的推理 Provider。

不采用 `LangGraph -> Hermes 多 Agent 主管 -> Hermes 子 Agent` 的双重编排。主管和动态派发仍由 LangGraph 明确表达，避免两套编排状态无法对齐。

## 2. 接入协议

首选 Hermes API Server 的 Runs API：

```text
POST /v1/runs
GET  /v1/runs/{run_id}
GET  /v1/runs/{run_id}/events
POST /v1/runs/{run_id}/stop
POST /v1/runs/{run_id}/approval
GET  /v1/capabilities
GET  /health/detailed
```

选择 Runs API 而不是直接启动 Hermes CLI 的原因：

- HTTP 调用不依赖终端 stdin/stdout 生命周期。
- 支持长任务状态查询。
- 支持 SSE 工具和生命周期事件。
- 支持取消。
- 支持审批。
- 支持能力探测和健康检查。
- Hermes 和 LangGraph 可以独立容器化、独立升级。

Hermes API Server 使用 OpenAI-compatible 协议，但请求中的 `model` 字段只是展示值；实际模型由 Hermes Profile 服务端配置。因此模型切换由 Runtime 配置和 Profile 配置共同完成。

## 3. Hermes Profile 策略

Hermes Profile 会隔离：

- 配置。
- API Key。
- Memory。
- Session。
- Skills。
- 状态数据库。
- 日志。

候选方案：

### 方案 A：单 Profile

所有专业 Agent 共用一个 Hermes Profile，通过请求 `instructions` 注入不同角色 Prompt。

优点：

- 部署简单。
- 只有一个 Hermes API 服务。
- 生成 Skill 可被所有角色共享。

缺点：

- 分诊、修复和审查的长期记忆互相污染。
- Skill 容易跨角色误用。
- 难以为不同角色配置不同模型与工具权限。

### 方案 B：按角色 Profile

至少创建：

```text
bugfix-triage
bugfix-supervisor
bugfix-investigator
bugfix-fixer
bugfix-reviewer
```

每个 Profile 独立启动 API Server，并由 `HermesEndpointRegistry` 按 Agent Spec 选择。

优点：

- 角色边界清晰。
- Prompt、模型、工具和生成 Skill 可以独立演进。
- Reviewer 不会直接继承 Fixer 的工作记忆。

缺点：

- 服务和配置数量增加。
- 需要多个端口或多个容器。

真实修复验证后决定：第一阶段至少物理部署两个 Hermes 权限域。只读服务承载分诊、
调查主管、调查 Agent、修复主管和 Reviewer；可写服务承载代码 Fixer 与测试工程师。
后端通过 Runtime 路由，后续可在不修改节点和工作流的情况下继续按角色拆分。

两个权限域的边界：

- 角色差异由独立 Agent Spec、Prompt 和输出 Schema 表达。
- 生成 Skill 通过独立共享卷供所有角色使用。
- 工作区分别以 `ro` 和 `rw` 挂载，不能用 Prompt 代替文件系统权限。
- Trace 必须记录 `agent_id`、Prompt Hash 和 Skill 使用情况，以便识别跨角色污染。
- 会话键包含节点 ID，避免迭代之间继承不必要的工具路径和上下文。

## 4. Skill 隔离

### 4.1 目录

```text
/opt/bugfix/skills/project/                # 镜像内或只读挂载
/opt/data/skills/                          # Hermes 自生成，可写目录
backend/.runtime/hermes-generated-skills/  # 宿主机观测目录，bind mount 到 /opt/data/skills
backend/.runtime/hermes-readonly-skills/   # 只读 Hermes 权限域使用的空 Skill 目录
```

Hermes 配置：

```yaml
skills:
  write_approval: false
  external_dirs:
    - /opt/bugfix/skills/project
```

### 4.2 权限

- 项目 Skill 使用只读 Volume Mount。
- Hermes Profile 的本地 Skill 目录使用独立宿主机 bind mount。早期设计使用 Named Volume；
  为了让平台后端可以扫描、Hash 和展示 generated skills，写入域当前使用
  `backend/.runtime/hermes-generated-skills`。
- 只读 Hermes 权限域承载 triage/supervisor/investigator/reviewer，这些 Agent 的
  `generated_skills=false`，因此挂载 `backend/.runtime/hermes-readonly-skills`
  空目录，避免大量生成 Skill 污染轻量节点上下文并导致超时。
- Hermes 镜像可能在空 `/opt/data/skills` 下自动 seed 官方 bundled skills。若只读域
  被 seed 出大量通用 Skill，triage/investigation 会显著变慢甚至超时。当前设计要求
  只读域 Agent 不读取 Skill、不调用文件/测试工具；`start_dependencies.sh` 会在启动前
  把只读域中非预期 Skill 移动到备份目录。
- Hermes 可以创建、修改和删除本地生成 Skill。
- 操作系统权限阻止 Hermes 修改项目 Skill。
- 项目 Skill 随应用镜像版本发布和回滚。
- 生成 Skill 随 Hermes 数据卷持续存在。

### 4.3 冲突

Hermes 对同名 Skill 采用本地目录优先。即使目录隔离，生成 Skill 仍可能使用与项目 Skill 相同的名称并遮蔽项目版本。

建议采用命名约定：

- 项目 Skill：`project-*`
- Hermes 生成 Skill：`learned-*`

本项目不人工审批 Hermes Skill 写入，但应记录：

- Skill 创建/更新/删除事件。
- Skill 内容 Hash。
- 触发该变化的 LangGraph Run。
- Run 使用了哪些 Skill。
- 同名遮蔽告警。

告警只做可观测性，不阻止 Hermes 自主学习。

### 4.4 第一版观测实现

当前已实现 `SkillObserver`：

- `intake` 节点记录运行前快照：
  - 项目 Skill 文件列表、大小、SHA-256。
  - Hermes 生成 Skill 文件列表、大小、SHA-256。
- 验证通过后、人工审批前执行 `observe_skills` 节点，记录运行后快照和差异：
  - generated skill 新增、修改、删除。
  - project skill 是否发生非预期变化。
  - project/generated 同名冲突。
  - 告警和事件列表。
- 观测结果写入 LangGraph State 的 `skill_observation`，并在最终 `summary.json` 中保存。
- Vue 运行详情页提供“Skill 学习”标签页，展示摘要、generated skill diff、冲突和观测目录。

限制：

- 第一版只能证明文件层面的新增/修改/隔离是否有效。
- “Hermes 是否在下一轮真正复用了某个 Skill”需要后续结合 Hermes 事件、工具调用、
  Prompt 上下文或 generated skill 命中日志继续增强。

## 5. Workspace 与沙箱

Hermes Profile 不是安全沙箱。工作目录与文件访问边界必须由 Docker 提供。

每个 Bug Run：

1. 源项目以只读方式提供给 Workspace Manager。
2. Workspace Manager 复制到 Run Volume。
3. Hermes 的执行工具只连接该 Run 的 Sandbox。
4. Sandbox 只挂载 Run Workspace。
5. 测试命令、编译和文件修改在 Sandbox 中执行。
6. Run 完成后保留或按 TTL 清理 Volume。

Hermes 不应直接获得宿主机 Docker Socket。推荐由平台提供受限的 Workspace/Test RPC 或每 Run 预创建 Sandbox。

## 6. Prompt 注入

Hermes API 支持在自身核心 System Prompt 之上叠加 `instructions`。平台传入：

- Agent 角色。
- 当前节点目标。
- Bug 信息。
- 上游结构化产物。
- 工作区引用。
- 允许的工具。
- 要求的 JSON Schema。
- 项目约束。

Prompt 文件由平台管理，不写入 Hermes 自生成 Skill 目录。

## 7. 输出和事件映射

Hermes 事件映射到 LangGraph：

| Hermes | LangGraph/Trace |
|---|---|
| run started | Agent node started |
| tool progress | custom stream event |
| token delta | messages/custom event |
| approval required | node diagnostic 或 interrupt |
| completed | AgentResult |
| failed | AgentExecutionError |
| stopping/cancelled | Run cancelled |

Hermes 最终输出必须经过平台 Schema 校验。Hermes 成功退出但结构化结果不合法时，节点仍视为失败或触发格式修复重试。

## 8. 模型 Provider

Agent Spec 不写死模型 API：

```yaml
runtime: hermes
profile: bugfix-shared
model_policy: default
```

Hermes 当前配置仍使用其内置的 `deepseek` Provider 字段，但这只是为了让 Hermes
调用内部 OpenAI-compatible Model Gateway。真实上游供应商由模型网关配置决定：

```yaml
model:
  provider: deepseek
  default: ${BUGFIX_HERMES_MODEL}
```

Secret 和部署配置：

```text
BUGFIX_MODEL_GATEWAY_API_KEY  # Hermes 调用内部模型网关的占位密钥，不是第三方模型 Key
BUGFIX_MODEL_GATEWAY_BASE_URL # 平台健康检查使用的内部模型网关地址
BUGFIX_HERMES_MODEL           # Hermes API 展示用模型名；真实上游模型由模型网关覆盖
```

第三方模型配置在前端“模型配置”页面填写，并写入
`backend/.runtime/model-gateway/config.json`。模型网关每次请求前热读取配置，当前支持：

- `deepseek`：OpenAI Chat Completions 兼容转发。
- `openai`：OpenAI Chat Completions 转发。
- `anthropic`：转换为 Anthropic Messages API，再转换回 OpenAI 风格响应。

具体模型仍需要用真实 Bug、工具调用和结构化输出评测后固定；Provider 能跑通不等于
具体模型已经通过生产验收。

至少验证：

- 工具调用正确率。
- JSON Schema 遵循率。
- 中文 Bug 理解。
- 代码修改能力。
- 长上下文。
- 并发限制和速率限制。
- API 稳定性。

## 9. 健康检查和容错

- 启动时调用 `/v1/capabilities`。
- 定时调用 `/health/detailed`。
- 请求使用幂等 Key。
- 节点超时后调用 Stop API。
- 重试生成新的 Hermes Run，但保留 LangGraph Node Attempt。
- 错误按连接、模型、工具、Schema、沙箱和取消分类。
- Provider 不可用时可以按配置切换备用 Runtime；第一阶段可只记录，不一定启用自动切换。

平台已经实现统一重试装饰器：

- Agent YAML 可覆盖最大次数、初始等待、最大等待、倍率和抖动。
- 只重试 Adapter 明确标记为 `RetryableExternalServiceError` 的错误。
- Hermes 连接失败、429、5xx 和明确的上游暂时故障允许重试。
- 每次重试通过 Custom Stream 发出 `retry_scheduled` 事件。
- 达到上限后抛出带服务名、尝试次数和最后错误的 `RetryExhaustedError`。
- 取消信号不被重试层吞掉，仍由 LangGraph/Hermes Stop 机制处理。

## 10. 已知风险

- Hermes 项目版本变化较快，需要固定镜像/Commit。
- 自动生成 Skill 会增加行为漂移。
- 单 Profile 会造成角色间经验污染。
- 多 Profile 会增加部署复杂度。
- 国内模型对 Hermes 工具调用协议的支持需要实测。
- Hermes API Server 给予完整工具访问，必须限制网络和文件边界。
- 自动 Skill 与 Prompt/模型同时变化时，问题归因更困难。

## 11. 官方参考

- [Hermes API Server](https://hermes-agent.nousresearch.com/docs/user-guide/features/api-server/)
- [Hermes Programmatic Integration](https://hermes-agent.nousresearch.com/docs/developer-guide/programmatic-integration)
- [Hermes Profiles](https://hermes-agent.nousresearch.com/docs/user-guide/profiles/)
- [Hermes Skills](https://hermes-agent.nousresearch.com/docs/user-guide/features/skills/)
- [Hermes Security](https://hermes-agent.nousresearch.com/docs/user-guide/security/)
- [Hermes Model Providers](https://hermes-agent.nousresearch.com/docs/integrations/providers)
- [Hermes Configuring Models](https://hermes-agent.nousresearch.com/docs/user-guide/configuring-models)
- [Hermes Environment Variables](https://hermes-agent.nousresearch.com/docs/reference/environment-variables)
- [DeepSeek Models & Pricing](https://api-docs.deepseek.com/quick_start/pricing)
- [DeepSeek Tool Calls](https://api-docs.deepseek.com/guides/tool_calls)
