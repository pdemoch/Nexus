from collections.abc import Iterator
from datetime import date, timedelta


def iter_partition_dates_alternating(
    start: date,
    end: date,
) -> Iterator[date]:
    if start > end:
        raise ValueError("A data inicial deve ser anterior ou igual à data final.")

    left = start
    right = end
    while left <= right:
        yield left
        left += timedelta(days=1)
        if left <= right:
            yield right
            right -= timedelta(days=1)


def partition_key_for_date(partition_date: date) -> str:
    return partition_date.isoformat()
