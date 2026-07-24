Bug 单：
{{ bug | tojson(indent=2) }}

你的调查任务：
{{ investigation_task | tojson(indent=2) }}

项目目录：{{ workspace.agent_path }}

请完成该任务，并给出发现、证据和根因假设。禁止修改文件。

