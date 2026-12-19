from decimal import Decimal


class ProductCodeNormalizationError(ValueError):
    pass


def normalize_product_code(
    value: object,
    report_id: int,
    row_number: int,
) -> str | None:
    if value is None:
        return None
    if isinstance(value, bool) or isinstance(value, float):
        raise ProductCodeNormalizationError(
            f"Report {report_id}, linha {row_number}: código do produto inválido."
        )
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ProductCodeNormalizationError(
                f"Report {report_id}, linha {row_number}: código do produto inválido."
            )
        if value == value.to_integral_value():
            normalized = format(value.quantize(Decimal(1)), "f")
        else:
            normalized = format(value, "f")
    elif isinstance(value, (int, str)):
        normalized = str(value).strip()
    else:
        raise ProductCodeNormalizationError(
            f"Report {report_id}, linha {row_number}: código do produto inválido."
        )
    return normalized or None
