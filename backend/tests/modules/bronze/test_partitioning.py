from datetime import date

from app.modules.bronze.application.partitioning import (
    iter_partition_dates_alternating,
    partition_key_for_date,
)


def test_alternating_partitions_start_at_both_interval_edges():
    dates = list(
        iter_partition_dates_alternating(
            date(2026, 1, 1),
            date(2026, 1, 6),
        )
    )

    assert dates == [
        date(2026, 1, 1),
        date(2026, 1, 6),
        date(2026, 1, 2),
        date(2026, 1, 5),
        date(2026, 1, 3),
        date(2026, 1, 4),
    ]
    assert partition_key_for_date(dates[1]) == "2026-01-06"
