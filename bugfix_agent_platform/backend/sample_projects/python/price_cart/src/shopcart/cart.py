"""包含待修复 Bug 的购物车计价逻辑。"""

from typing import TypedDict


class CartItem(TypedDict, total=False):
    """购物车条目。"""

    name: str
    price: float
    quantity: int


def cart_total(items: list[CartItem]) -> float:
    """计算购物车总价。"""

    # 故意保留的 Bug：忽略 quantity，导致多件商品只按一件计价。
    return sum(float(item["price"]) for item in items)
