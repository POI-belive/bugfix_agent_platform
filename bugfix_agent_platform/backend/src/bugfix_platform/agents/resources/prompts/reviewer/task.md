Bug 单：
{{ bug | tojson(indent=2) }}

调查结果：
{{ investigation_results | tojson(indent=2) }}

Fixer 报告：
{{ repair | tojson(indent=2) }}

项目目录：{{ workspace.agent_path }}

请审查当前工作区中的实际变更，并决定是否批准进入质量门禁。

