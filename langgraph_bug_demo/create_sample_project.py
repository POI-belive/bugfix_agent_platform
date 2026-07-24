"""Create a deliberately buggy local Python project used by the demo."""

from pathlib import Path


ROOT = Path(__file__).resolve().parent / "sample_bug_project"


FILES = {
    "shopping/__init__.py": "",
    "shopping/pricing.py": '''"""Pricing helpers for the sample checkout service."""


def discounted_total(cents: int, discount_percent: int) -> int:
    """Return the final price after a percentage discount."""
    if cents < 0:
        raise ValueError("cents must not be negative")
    if not 0 <= discount_percent <= 100:
        raise ValueError("discount_percent must be between 0 and 100")

    # BUG: this returns only the discount amount, not the final customer price.
    return cents * discount_percent // 100
''',
    "tests/__init__.py": "",
    "tests/test_pricing.py": '''import unittest

from shopping.pricing import discounted_total


class PricingTests(unittest.TestCase):
    def test_twenty_percent_discount_keeps_eighty_percent(self):
        self.assertEqual(discounted_total(10_000, 20), 8_000)

    def test_zero_discount_keeps_original_price(self):
        self.assertEqual(discounted_total(5_000, 0), 5_000)

    def test_full_discount_returns_zero(self):
        self.assertEqual(discounted_total(5_000, 100), 0)


if __name__ == "__main__":
    unittest.main()
''',
    "BUG_REPORT.md": '''# Customer report

When a customer applies a 20% coupon to an item priced at 100.00, checkout shows 20.00.
Expected total: 80.00.
Actual total: 20.00.

Reproduction: call `discounted_total(10000, 20)`.
''',
    "README.md": "# Sample checkout project\n\nRun tests with `python3 -m unittest discover -s tests -v`.\n",
}


def main() -> None:
    for relative_path, content in FILES.items():
        path = ROOT / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    print(ROOT)


if __name__ == "__main__":
    main()
