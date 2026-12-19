from datetime import date


def rolling_refresh_window(today: date) -> tuple[date, date]:
    month_index = today.month - 1 - 3
    year = today.year + month_index // 12
    month = month_index % 12 + 1
    return date(year, month, 1), today
