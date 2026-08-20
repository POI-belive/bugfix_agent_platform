"""统计工具现有测试；初始版本故意缺少空数据场景。"""

from statslite import average


def test_average_regular_values() -> None:
    assert average([1, 2, 3]) == 2
