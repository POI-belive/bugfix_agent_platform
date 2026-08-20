Bug 单：
{{ bug | tojson(indent=2) }}

你的调查任务：
{{ investigation_task | tojson(indent=2) }}

平台预扫描的工作区快照：
{{ workspace_snapshot | tojson(indent=2) }}

项目目录：{{ workspace.agent_path }}

请完成该任务，并给出发现、证据和根因假设。禁止修改文件。

执行要求：
- 不要调用工具，不要运行测试。
- 优先基于快照中的 BUG/README、src 目录、tests 目录，以及任务中提到的函数或文件判断。
- 对影响面只做有限搜索：搜索核心符号和直接导入/调用位置即可；没有发现其他调用方时直接说明。
- 不要为了“完全确认所有可能路径”而持续搜索。

最终只返回如下形状的 JSON：
{
  "task_id": "{{ investigation_task.id }}",
  "findings": ["发现 1"],
  "evidence": ["文件路径、符号、命令结果或错误信息"],
  "root_cause_hypothesis": "根因假设"
}
