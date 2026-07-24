"""计算器现有测试；初始版本故意缺少除零场景。"""

from calculator import safe_divide


def test_safe_divide_regular_numbers() -> None:
    assert safe_divide(10, 2) == 5

