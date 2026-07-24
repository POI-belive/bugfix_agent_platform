# LangGraph 多智能体 Bug 修复 Demo

这是一个可本地运行的最小 Demo，用来演示：

- LangGraph 父图 + 子图；
- 分诊、调查主管、代码定位、失败分析、调查汇总、修复和审查分别由独立 Codex Agent 执行；
- 调查主管输出的 `delegated_agents` 通过 LangGraph `Send` 动态创建专家任务，不再由静态边强制启动全部专家；
- 修复后测试与审查并行；
- 测试失败后的返工循环；
- 运行拓扑、并行扇出/汇合、条件分支和返工回路；
- 点击节点或时间线查看输入、输出、条件路由原因；
- 回放已完成运行的任意事件位置。

Demo 故意不接入客诉平台、Git 或真实 CI。输入是一个本机项目目录，系统会复制该目录到 `runs/<run-id>/project`，只修改这份隔离副本。

## 快速开始

```bash
cd /Users/zyb/Documents/技术调研/langgraph_bug_demo
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python create_sample_project.py
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python app.py
```

访问 http://127.0.0.1:8000 。页面默认使用内置的 `sample_bug_project`。

页面有两种演示路径：

- `一次通过`：修复、测试、审查均通过，进入“提交人工审核”。
- `首轮模拟失败后返工`：第一轮只在隔离副本中故意写入一个不完整的演示补丁，不调用所选 Agent；测试与审查拒绝它；`quality_gate` 会沿红色虚线回到 `fixer`，第二轮才运行所选执行器。这个选项只用于直观看到真实的回路，生产修复器不应故意生成已知错误的补丁。

页面默认使用“标准 - 逐步显示”节奏，并通过 Server-Sent Events 实时接收每个节点事件。因此不会再因本地规则执行过快而只看到最终结果。若只想验证输出，可选择“即时 - 仅验证结果”。

也可用命令行运行：

```bash
.venv/bin/python demo_cli.py sample_bug_project --fixer codex --agents codex
.venv/bin/python demo_cli.py sample_bug_project --fixer rules --agents simulated
```

## Agent 执行模式

- `codex`：Triage、Investigation Supervisor、Repository Inspector、Test Failure Analyst、Synthesis、Fixer、Code Review 各自独立调用一次 `codex exec`。节点事件保存结构化交接物和原始 Agent 回答。
- `simulated`：仅用于离线回归测试，使用确定性测试替身，不应用于评估多 Agent 协作效果。
- 文件复制、测试执行与质量门禁是确定性工具节点，不伪装成 Agent。

## 修复模式

- `codex`：调用已登录的 `codex exec`，让 Codex 在隔离副本中诊断、修改并运行测试。
- `rules`：只针对本 Demo 的折扣计算 Bug 使用确定性修复器；便于离线验证图逻辑。
- `auto`：优先 Codex；若 CLI 失败则回退到规则修复器，并在事件中记录回退。

## 工作流

```text
父图
  Triage 子图
  → Investigation 子图（主管计划 → Send 动态派发专家 → 汇总）
  → Fix 子图（Codex 或规则修复器）
  → Validation 子图（tester + reviewer 并行）
  → quality_gate
     ├─ 通过：ready_for_review
     ├─ 失败且未超上限：回到 Fix 子图
     └─ 失败且达到上限：needs_human
```

## 官方可视化：LangSmith Studio

本地页面是本 Demo 的业务可视化层，专门显示返工回路和每个 Agent 的证据。LangGraph 官方提供的成熟开发/调试视图是 **LangSmith Studio**，而不是 n8n 式的拖拽编排画布。Studio 可显示图架构、实际经过的节点、中间状态、提示词、工具调用与结果，并支持从历史步骤重新运行。

要把本 Demo 接到 Studio：

```bash
cd /Users/zyb/Documents/技术调研/langgraph_bug_demo
.venv/bin/python -m pip install "langgraph-cli[inmem]"
cp .env.example .env
# 在 .env 中填入自己的 LANGSMITH_API_KEY
langgraph dev
```

命令输出会给出 Studio 地址，通常是：

```text
https://smith.langchain.com/studio/?baseUrl=http://127.0.0.1:2024
```

`langgraph dev` 的内存服务只适合开发和测试。生产环境应使用带持久化存储的 Agent Server 或自建同等能力的服务。若不希望将 trace 发送到 LangSmith，请保留 `.env` 中的 `LANGSMITH_TRACING=false`；Studio 仍需要 LangSmith API key 连接本地服务。

## 注意

这是架构验证 Demo，不是生产安全方案。生产化前必须引入短期 Git 凭据、容器/Kubernetes 隔离、持久化检查点、CI 回调、人工审批、审计与成本控制。
