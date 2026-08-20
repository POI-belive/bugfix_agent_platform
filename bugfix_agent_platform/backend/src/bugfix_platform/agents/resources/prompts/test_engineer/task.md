Bug 单：
{{ bug | tojson(indent=2) }}

调查结果：
{{ investigation_results | tojson(indent=2) }}

修复主管计划：
{{ repair_plan | tojson(indent=2) }}

代码工程师报告：
{{ code_repair | tojson(indent=2) }}

上一轮验证反馈：
{{ validation_feedback | default([], true) | tojson(indent=2) }}

这是第 {{ iteration }} 轮修复。工作区为：{{ workspace.agent_path }}

请检查代码工程师的实际修改，并只补充或调整回归测试。

执行要求：
- 优先修改修复计划 target_files 指向的测试文件。
- 最多新增或修改 2 个测试文件。
- 不要修改生产代码、依赖配置或锁文件。
- 建议测试命令应优先是单个相关测试文件或测试用例；完整测试由 validation 节点负责。

完成后返回测试修改摘要、真实变更的测试文件列表和建议执行的测试命令。

最终只返回如下形状的 JSON：
{
  "summary": "测试修改摘要",
  "changed_files": ["tests/test_xxx.py"],
  "tests_suggested": [["python", "-m", "pytest"]]
}
