Bug 单：
{{ bug | tojson(indent=2) }}

分诊结论：
{{ triage | tojson(indent=2) }}

项目目录：{{ workspace.agent_path }}

请生成 1 到 4 个并行调查任务。任务应覆盖根因定位、影响范围和回归测试策略。

