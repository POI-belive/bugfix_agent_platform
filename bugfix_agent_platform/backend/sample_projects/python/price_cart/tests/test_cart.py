"""购物车现有测试；初始版本故意只覆盖数量为 1 的场景。"""

from shopcart import cart_total


def test_cart_total_single_quantity_items() -> None:
    assert cart_total(
        [
            {"name": "book", "price": 12.5, "quantity": 1},
            {"name": "pen", "price": 2.0, "quantity": 1},
        ]
    ) == 14.5
