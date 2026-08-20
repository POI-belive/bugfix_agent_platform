Bug 单：
{{ bug | tojson(indent=2) }}

调查结果：
{{ investigation_results | tojson(indent=2) }}

平台预扫描的工作区快照：
{{ workspace_snapshot | tojson(indent=2) }}

修复主管计划：
{{ repair_plan | tojson(indent=2) }}

上一轮验证反馈：
{{ validation_feedback | default([], true) | tojson(indent=2) }}

这是第 {{ iteration }} 轮修复。工作区为：{{ workspace.agent_path }}

请直接在工作区修改生产代码，但不要修改测试文件。

执行要求：
- 优先修改修复计划 target_files 中的文件。
- 不要修改超过 3 个生产代码文件，除非修复计划明确要求。
- 不要搜索文件，不要读取其他文件，不要调用测试命令。
- 基于 workspace_snapshot 中的文件内容直接生成最小 edit_file 修改。
- 不要运行完整测试套件；如需建议测试，只返回最小相关 pytest 命令。
- 如果无法在当前约束内安全修复，请返回 summary 说明原因，不要扩大范围。

完成后返回修复摘要、真实变更文件列表和建议执行的测试。

最终只返回如下形状的 JSON：
{
  "summary": "生产代码修复摘要",
  "changed_files": ["src/example.py"],
  "tests_suggested": [["python", "-m", "pytest"]]
}
