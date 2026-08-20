"""包含待修复 Bug 的 Slug 生成器。"""


def slugify(value: str) -> str:
    """把标题转换为 URL slug。"""

    lowered = value.lower()
    # 故意保留的 Bug：每个非字母数字字符都会变成 '-'，没有合并连续分隔符。
    return "".join(character if character.isascii() and character.isalnum() else "-" for character in lowered)
