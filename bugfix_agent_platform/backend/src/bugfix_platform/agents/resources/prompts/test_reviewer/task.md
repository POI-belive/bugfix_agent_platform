Bug 单：
{{ bug | tojson(indent=2) }}

调查结果：
{{ investigation_results | tojson(indent=2) }}

修复团队报告：
{{ repair | tojson(indent=2) }}

平台生成的完整 Diff：
{{ workspace_diff }}

平台检测到的真实变更文件：
{{ actual_changed_files | tojson(indent=2) }}

隔离沙箱测试报告：
{{ test_report | tojson(indent=2) }}

请只依据以上完整证据进行静态审查，不要调用工具或访问项目目录，并仅从测试充分性和
可信度角度决定是否批准。
