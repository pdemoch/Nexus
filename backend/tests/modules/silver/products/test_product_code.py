from decimal import Decimal

from app.modules.silver.products.application.product_code import normalize_product_code


def test_normalize_product_code_preserves_codes_and_removes_integral_decimal_suffix():
    assert normalize_product_code("00410090", 152, 1) == "00410090"
    assert normalize_product_code(Decimal("43001.0"), 152, 2) == "43001"
