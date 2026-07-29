# BugFix Agent Platform 前端设计文档

文档状态：已确认并进入实现  
版本：0.1  
日期：2026-07-29

## 1. 文档目的

本目录是前端项目的设计基线。需求、交互、视觉、技术架构、接口契约和开发顺序已经
确认，当前前端实现以这些文档为依据持续演进。

## 2. 文档索引

1. [需求规格](01-requirements.md)
2. [信息架构与交互设计](02-information-architecture.md)
3. [工作流画布设计](03-workflow-canvas.md)
4. [视觉设计规范](04-visual-design.md)
5. [前端技术架构](05-technical-architecture.md)
6. [前后端接口契约](06-api-contract.md)
7. [开发计划与验收](07-development-plan.md)
8. [待确认问题](08-open-questions.md)

## 3. 当前设计结论

- 产品定位：面向研发与审核人员的工作流运行控制台。
- 第一阶段重点：运行、观察、诊断和人工审批，不编辑 LangGraph 拓扑。
- 前端框架：Vue 3、TypeScript、Vite。
- 流程画布：Vue Flow。
- 自动布局：ELK.js；当前首版在主线程异步布局，超大图时再迁移到 Web Worker。
- 组件库：Element Plus，使用自定义设计令牌统一外观。
- 状态管理：Pinia。
- LangGraph 接入：官方 JavaScript SDK。
- 后端扩展：在现有 Agent Server 中增加自定义平台接口，不另起重复的编排服务。
- 实时状态：组合使用 `tasks`、`updates`、`custom` 流事件。
- 节点位置：自动布局为默认并允许拖动；布局持久化作为下一次增强项。

## 4.1 当前已实现

- 运行列表、搜索和状态筛选。
- 结构化 Bug 表单与 Thread/Run 创建。
- Vue Flow 父图、四个子图、主管 Agent 和执行 Agent。
- ELK 分层布局、拖动、锁定、小地图、适应画布和当前节点聚焦。
- `tasks`、`updates`、`custom` 流事件归一化与 4 秒状态兜底刷新。
- 节点输入、输出、进度、错误和执行历史抽屉。
- 测试、Reviewer、质量门禁和完整 State 视图。
- 信息补充与 Patch 审批表单。
- 项目列表、UI Definition、Artifact、Diff 和健康检查平台接口。
- 前端生产 Dockerfile、Nginx 代理和 Compose 服务。

## 5. 设计原则

1. 工作流结构优先于装饰。
2. 父图、子图、主管 Agent、执行 Agent 必须通过结构和标签双重区分。
3. 运行状态不能只靠颜色表达，必须同时有文字或图标。
4. 常用任务使用表单完成，不要求用户手写 JSON。
5. 原始 JSON 保留为高级调试视图，不作为默认视图。
6. 节点详情采用概览优先、逐层展开，避免一次展示整个 State。
7. 实时事件断开后可以恢复，页面刷新后可以从 Thread State 重建。
8. 所有错误必须回答三件事：哪里失败、为什么失败、下一步能做什么。

## 6. 参考资料

- [Vue Flow 官方文档](https://vueflow.dev/)
- [Vue Flow 嵌套节点](https://vueflow.dev/examples/nodes/nesting.html)
- [Vue Flow 自动布局说明](https://vueflow.dev/examples/layout/simple.html)
- [Eclipse ELK Layered](https://eclipse.dev/elk/reference/algorithms/org-eclipse-elk-layered.html)
- [LangGraph JavaScript SDK](https://langchain-ai.github.io/langgraphjs/reference/modules/langgraph-sdk.html)
- [LangGraph Streaming API](https://langchain-ai.github.io/langgraph/cloud/how-tos/streaming/)
- [LangGraph Agent Server 自定义路由](https://docs.langchain.com/langsmith/custom-routes)
