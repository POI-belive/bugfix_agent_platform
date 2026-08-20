# 购物车总价忽略商品数量

购物车中同一商品数量大于 1 时，`cart_total` 只计算了单价，没有乘以 `quantity`。

期望：每一项金额为 `price * quantity`，缺省 quantity 可按 1 处理。

验收示例：

```python
cart_total([{"name": "book", "price": 12.5, "quantity": 3}]) == 37.5
```
