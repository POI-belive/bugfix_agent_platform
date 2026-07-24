Bug 单：
{{ bug | tojson(indent=2) }}

调查结果：
{{ investigation_results | tojson(indent=2) }}

上一轮验证反馈：
{{ validation_feedback | default([], true) | tojson(indent=2) }}

这是第 {{ iteration }} 轮修复。工作区为：{{ workspace.agent_path }}

请直接在工作区修改代码和测试。完成后返回修复摘要、真实变更文件列表和建议执行的测试。

