# M6 Python Bug 样例

这些项目用于验证多 Agent Bug 修复工作流的第一阶段验收路径。每个样例都故意保留一个
真实代码缺陷，并提供 `BUG.md` 作为 Agent 可调查的项目内线索。

| 项目 | 目标路径 | 样例重点 |
|---|---|---|
| `division_bug` | Happy Path | 除数为零应抛出 `ValueError`，并补充回归测试 |
| `slug_normalizer` | 测试失败返工 | Slug 连续分隔符需要合并，首尾连字符需要剔除 |
| `price_cart` | Reviewer 反馈返工 | 购物车总价必须乘以商品数量 |
| `ambiguous_stats_bug` | 信息不足/主动推断 | 输入可非常模糊，Agent 应结合 `BUG.md` 推断空数据平均值问题 |

这些样例的现有测试通常只覆盖正常路径，因此初始 `pytest` 可能通过。真实工作流需要由
调查、修复和测试 Agent 补充缺失回归测试，再由沙箱测试和 Reviewer 共同验收。
