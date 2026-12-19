from decimal import Decimal

from app.modules.bronze.application.schema_profiler import SchemaProfiler


def test_schema_profiler_classifies_decimal_as_a_number():
    profiler = SchemaProfiler()

    profiler.observe({"amount": Decimal("12.34"), "count": 12})

    assert profiler.snapshot() == {
        "amount": ["number"],
        "count": ["integer"],
    }


def test_schema_profiler_keeps_structured_objects_distinct_from_numbers():
    profiler = SchemaProfiler()

    profiler.observe({"amount": Decimal("12.34"), "metadata": {"source": "gobi"}})

    assert profiler.snapshot() == {
        "amount": ["number"],
        "metadata": ["object"],
    }
