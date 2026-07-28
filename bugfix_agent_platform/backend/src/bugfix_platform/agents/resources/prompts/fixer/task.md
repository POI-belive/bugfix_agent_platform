Bug 单：
{{ bug | tojson(indent=2) }}

调查结果：
{{ investigation_results | tojson(indent=2) }}

修复主管计划：
{{ repair_plan | tojson(indent=2) }}

上一轮验证反馈：
{{ validation_feedback | default([], true) | tojson(indent=2) }}

这是第 {{ iteration }} 轮修复。工作区为：{{ workspace.agent_path }}

请直接在工作区修改生产代码，但不要修改测试文件。完成后返回修复摘要、真实变更文件
列表和建议执行的测试。

最终只返回如下形状的 JSON：
{
  "summary": "生产代码修复摘要",
  "changed_files": ["src/example.py"],
  "tests_suggested": [["python", "-m", "pytest"]]
}
