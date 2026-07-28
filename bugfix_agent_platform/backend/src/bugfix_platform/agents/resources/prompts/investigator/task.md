Bug 单：
{{ bug | tojson(indent=2) }}

你的调查任务：
{{ investigation_task | tojson(indent=2) }}

项目目录：{{ workspace.agent_path }}

请完成该任务，并给出发现、证据和根因假设。禁止修改文件。

最终只返回如下形状的 JSON：
{
  "task_id": "{{ investigation_task.id }}",
  "findings": ["发现 1"],
  "evidence": ["文件路径、符号、命令结果或错误信息"],
  "root_cause_hypothesis": "根因假设"
}
