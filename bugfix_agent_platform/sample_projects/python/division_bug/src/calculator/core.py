"""包含待修复 Bug 的示例实现。"""


def safe_divide(dividend: float, divisor: float) -> float:
    """执行除法；除数为零时应抛出 ValueError。"""

    if divisor == 0:
        # 故意保留的 Bug：返回 0 会掩盖调用方输入错误。
        return 0
    return dividend / divisor

