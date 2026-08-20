Bug 单：
{{ bug | tojson(indent=2) }}

调查结果：
{{ investigation_results | tojson(indent=2) }}

平台预扫描的工作区快照：
{{ workspace_snapshot | tojson(indent=2) }}

上一轮验证反馈：
{{ validation_feedback | default([], true) | tojson(indent=2) }}

这是第 {{ iteration }} 轮修复。工作区为：{{ workspace.agent_path }}

请制定本轮修复计划，分别列出生产代码任务、回归测试任务、禁止修改范围和验收标准。

最终只返回如下形状的 JSON：
{
  "strategy": "修复策略",
  "code_tasks": [
    {
      "id": "code-fix-main",
      "objective": "生产代码修改目标",
      "target_files": ["src/example.py"],
      "constraints": ["保持最小修改"]
    }
  ],
  "test_tasks": [
    {
      "id": "test-regression-main",
      "objective": "回归测试目标",
      "scenarios": ["覆盖复现步骤"],
      "target_files": ["tests/test_example.py"]
    }
  ],
  "acceptance_criteria": ["沙箱测试通过"],
  "forbidden_changes": ["无关重构", "删除测试"]
}
