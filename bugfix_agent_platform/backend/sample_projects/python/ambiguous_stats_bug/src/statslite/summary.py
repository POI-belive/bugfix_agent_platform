"""包含待修复 Bug 的统计摘要逻辑。"""


def average(values: list[float]) -> float:
    """计算平均值。"""

    if not values:
        # 故意保留的 Bug：静默返回 0 会混淆“无数据”和“真实平均值为 0”。
        return 0.0
    return sum(values) / len(values)
