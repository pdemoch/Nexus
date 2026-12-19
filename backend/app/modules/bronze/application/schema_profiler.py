from collections import defaultdict
from decimal import Decimal
from typing import Any


def _type_name(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, (float, Decimal)):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    return "object"


class SchemaProfiler:
    def __init__(self) -> None:
        self._observed: dict[str, set[str]] = defaultdict(set)

    def observe(self, record: dict[str, Any]) -> None:
        for column, value in record.items():
            self._observed[column].add(_type_name(value))

    def snapshot(self) -> dict[str, list[str]]:
        return {
            column: sorted(types)
            for column, types in sorted(self._observed.items())
        }
