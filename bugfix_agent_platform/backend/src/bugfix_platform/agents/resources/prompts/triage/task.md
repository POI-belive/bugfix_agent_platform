请分析以下 Bug：

- 标题：{{ bug.title }}
- 描述：{{ bug.description }}
- 复现步骤：{{ bug.reproduction_steps | tojson }}
- 预期行为：{{ bug.expected_behavior or "未提供" }}
- 实际行为：{{ bug.actual_behavior or "未提供" }}
- Python 项目目录：{{ workspace.agent_path }}

判断现有信息是否足够进入自动调查，并给出风险等级。不要修改任何文件。

说明：
- 用户输入可能非常粗糙，甚至只选择了项目而没有明确描述 Bug。
- 如果项目中存在 BUG.md、README、失败测试、明显 TODO/注释或可直接验证的异常线索，应主动归纳并推断可能的 Bug，不要因为表单字段为空就直接判定信息不足。
- 只有在缺少可验证线索、无法确定调查方向，或风险等级为 high 且未获授权时，才将 ready 设为 false 并列出需要人工补充的信息。
- 如果标题、描述、复现、预期/实际行为已经足够明确，不要调用工具，直接输出 JSON。
- 如果必须查看项目，最多调用 2 次工具，只提取分诊所需的最小线索。
