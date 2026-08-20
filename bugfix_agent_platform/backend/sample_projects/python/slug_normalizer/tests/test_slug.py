"""Slug 现有测试；初始版本故意缺少连续分隔符场景。"""

from texttools import slugify


def test_slugify_simple_title() -> None:
    assert slugify("Hello World") == "hello-world"
