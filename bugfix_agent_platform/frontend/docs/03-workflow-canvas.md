# 工作流画布设计

文档状态：待评审  
版本：0.1  
日期：2026-07-29

## 1. 选型结论

采用 Vue Flow + ELK.js。

### 1.1 Vue Flow 的职责

- 渲染节点和边。
- 缩放、平移、框选和键盘操作。
- 节点拖动。
- 自定义 Vue 节点与边。
- 父子节点和嵌套图。
- 小地图、背景和画布控制。

### 1.2 ELK.js 的职责

- 自动计算父图和子图的坐标。
- 减少交叉边。
- 处理 compound graph。
- 处理跨层级边和正交连线。
- 在节点展开、收起和动态 Agent 数量变化时重新布局。

Vue Flow 官方明确说明不内置自动布局，因此不能只使用 Vue Flow。Dagre 可满足简单
DAG，但父图、子图和跨层级边是本项目核心，优先选用支持 compound graph 的 ELK
Layered。

### 1.3 AntV X6 的定位

X6 支持 Vue 节点、组合、拖动嵌入、展开收起和丰富编辑插件。如果未来产品需要在
浏览器里新增节点、编辑边、配置端口并生成工作流代码，应重新评估 X6。

当前阶段是运行监控，不是图编辑器。Vue Flow 的组件模型更轻，和 Vue 3 状态更新的
结合更直接。

## 2. 画布不是拓扑编辑器

第一阶段拖动节点只改变视觉位置，不改变：

- LangGraph 节点定义。
- 边和条件路由。
- 父子图关系。
- Agent 分发策略。
- 后端工作流文件。

画布必须带有“只读拓扑”提示，防止用户把拖动理解为修改真实工作流。

## 3. 层级模型

### 3.1 父图阶段节点

- 接收任务。
- 分诊。
- 信息补充。
- 调查。
- 调查汇总。
- 修复。
- 验证。
- 人工审批。
- 交付。
- 失败终止。
- 平台异常终止。

父图阶段节点使用较大的容器或阶段卡片。

### 3.2 子图容器

- 分诊子图。
- 调查子图。
- 修复子图。
- 验证子图。

子图既是父图中的阶段节点，也是内部 Agent 的容器。默认建议：

- 未执行阶段保持收起。
- 当前阶段自动展开。
- 已完成阶段收起但保留摘要。
- 用户可以手动展开多个阶段。

用户的手动展开选择优先于自动策略，直到点击“跟随当前节点”。

### 3.3 Agent 角色

| 类别 | 节点 | 视觉语义 |
|---|---|---|
| 主管 Agent | supervisor_agent、repair_supervisor_agent | 分配任务、制定策略 |
| 执行 Agent | triage_agent、investigator_agent、fixer_agent、test_engineer_agent | 执行专业任务 |
| 审核 Agent | reviewer_agent、test_reviewer_agent | 独立审核 |
| 平台节点 | intake、run_tests、aggregate、quality_gate、deliver | 确定性逻辑 |
| 人工节点 | request_more_information、human_approval | 等待用户输入 |

角色差异不能只靠颜色。节点标题前使用统一图标，副标题显示“主管 Agent”“执行
Agent”“平台检查”等角色文字。

## 4. 实际工作流映射

```mermaid
flowchart LR
    Intake["接收任务"]
    Triage["分诊子图"]
    Info["补充信息"]
    Investigation["调查子图"]
    Aggregate["调查汇总"]
    Repair["修复子图"]
    Validation["验证子图"]
    Approval["人工审批"]
    Deliver["生成产物"]
    Fail["修复失败"]
    PlatformFail["平台异常"]

    Intake --> Triage
    Triage -->|信息不足或高风险| Info
    Info --> Triage
    Triage -->|可处理| Investigation
    Investigation --> Aggregate
    Aggregate --> Repair
    Repair --> Validation
    Validation -->|通过| Approval
    Validation -->|需返工| Repair
    Validation -->|轮次耗尽| Fail
    Validation -->|外部组件异常| PlatformFail
    Approval -->|批准| Deliver
    Approval -->|拒绝| Repair
    Approval -->|轮次耗尽| Fail
```

## 5. 子图设计

### 5.1 调查子图

```mermaid
flowchart LR
    Supervisor["调查主管 Agent"]
    I1["调查 Agent A"]
    I2["调查 Agent B"]
    IN["调查 Agent N"]

    Supervisor --> I1
    Supervisor --> I2
    Supervisor --> IN
```

调查 Agent 数量由 `Send` 动态生成。画布按任务 ID 创建实例节点，例如
`investigator:api-contract`，不能把多个并发任务压成一个无法区分的节点。

### 5.2 修复子图

```mermaid
flowchart LR
    Begin["开始本轮"]
    Supervisor["修复主管 Agent"]
    Fixer["代码工程师 Agent"]
    TestEngineer["测试工程师 Agent"]
    Aggregate["汇总修复声明"]

    Begin --> Supervisor --> Fixer --> TestEngineer --> Aggregate
```

节点顶部展示“第 N 轮”。发生返工时，默认复用同一拓扑并刷新为当前轮数据；详情
面板可切换历史轮次。画布边上显示返工原因摘要。

### 5.3 验证子图

```mermaid
flowchart LR
    Tests["沙箱测试"]
    CodeReview["代码 Reviewer"]
    TestReview["测试 Reviewer"]
    Aggregate["汇总审查"]
    Gate["质量门禁"]

    Tests --> CodeReview
    Tests --> TestReview
    CodeReview --> Aggregate
    TestReview --> Aggregate
    Aggregate --> Gate
```

并行 Reviewer 在画布中上下排列，进入和汇合的边保持对称。

## 6. 状态系统

节点状态：

- `idle`：尚未执行。
- `queued`：已进入调度。
- `running`：正在执行。
- `retrying`：等待或正在重试。
- `succeeded`：执行完成且通过。
- `not_passed`：执行完成但业务检查未通过。
- `waiting_human`：等待人工。
- `failed`：节点执行失败。
- `platform_error`：外部组件或平台失败。
- `cancelled`：运行被取消。
- `skipped`：本次路径未经过。

每个状态同时包含：

- 图标。
- 文本。
- 边框或底色。
- 可选的状态动效。

运行中节点仅使用轻微的边框流动或进度条，不使用发光和持续缩放。

## 7. 边设计

- 正常路径：实线。
- 条件路径：带标签的实线。
- 返工路径：琥珀色回环边，标签包含“返工”或“人工拒绝”。
- 平台错误：红色边。
- 未走路径：低对比度。
- 已走路径：提高对比度。
- 当前正在传递：短暂流动动画，遵循 Reduced Motion。

所有条件边必须展示人类可读标签，不能只显示函数名。

## 8. 自动布局规则

### 8.1 默认方向

- 父图：从左到右。
- 子图：从左到右。
- 并行分支：从上到下分布。

### 8.2 ELK 关键策略

- `elk.algorithm = layered`
- `elk.direction = RIGHT`
- `elk.edgeRouting = ORTHOGONAL`
- `elk.hierarchyHandling = INCLUDE_CHILDREN`
- 节点间距根据层级分别设置。
- 布局在 Web Worker 中执行。

具体数值在视觉原型阶段通过真实节点内容校准，不在文档阶段写死。

### 8.3 重排时机

- 初次加载工作流。
- 展开或收起子图。
- 动态 Investigator 数量发生变化。
- 用户点击“自动整理”。
- 窗口从简化模式回到桌面模式。

实时状态变化不触发重排，避免运行过程中画布跳动。

## 9. 拖动与布局保存

- 节点拖动启用吸附和辅助对齐线。
- 子节点限制在展开后的父容器内。
- 拖动父容器时子节点一起移动。
- “锁定布局”后禁止拖动。
- “自动整理”恢复 ELK 布局。
- 第一阶段使用 `localStorage` 按 `workflow_id + graph_version` 保存布局。
- 图版本变化后旧布局失效，自动重新计算。

如果确认需要团队共享布局，再增加后端布局接口。

## 10. 画布控制

- 放大。
- 缩小。
- 适应视图。
- 聚焦当前节点。
- 自动整理。
- 锁定或解锁布局。
- 展开或收起全部子图。
- 小地图开关。
- 状态图例。

## 11. 防重叠验证

自动化测试至少覆盖：

- 父图全部展开。
- 1、2、4 个 Investigator。
- 第二轮返工。
- Reviewer 并行分支。
- 人工审批等待状态。
- 1280、1440、1920 像素宽度。

测试读取所有可见节点的 Bounding Box，任何非父子关系节点相交即失败。边标签不得
覆盖节点主内容。

