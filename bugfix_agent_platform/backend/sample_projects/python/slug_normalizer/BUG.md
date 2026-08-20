# Slug 生成结果包含多余连字符

`slugify(" Hello,  AI   World!! ")` 当前会生成包含连续连字符或首尾连字符的结果。

期望：只保留小写字母和数字，非字母数字分隔符合并为单个 `-`，并去掉首尾 `-`。

验收示例：

```python
slugify(" Hello,  AI   World!! ") == "hello-ai-world"
slugify("BugFix Agent 平台") == "bugfix-agent"
```
