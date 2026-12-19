from decimal import Decimal

import pytest

from app.modules.planning.application.forecasting import forecast_monthly_series


def test_forecast_uses_lead_months_for_seasonal_alignment():
    values = [Decimal(month) for month in range(1, 25)]

    result = forecast_monthly_series(
        values,
        horizon=2,
        lead_months=2,
        first_month_index=0,
    )

    assert result.model == "seasonal_mean_3y"
    assert result.quantities == [Decimal("8.0"), Decimal("9.0")]


def test_forecast_rejects_negative_history_instead_of_clipping_it():
    with pytest.raises(ValueError, match="quantidades negativas"):
        forecast_monthly_series([Decimal("4"), Decimal("-1")])


def test_seasonal_naive_keeps_month_alignment_across_a_long_lead():
    values = [
        Decimal(0)
        if month == 0
        else Decimal(10)
        if month % 12 == 0
        else Decimal(1)
        for month in range(36)
    ]

    result = forecast_monthly_series(
        values,
        horizon=1,
        lead_months=13,
        first_month_index=0,
    )

    assert result.model == "seasonal_naive"
    assert result.quantities == [Decimal("10.0")]


def test_forecast_returns_zero_for_a_series_without_demand():
    result = forecast_monthly_series([Decimal(0)] * 18, horizon=3)

    assert result.model == "zero_demand"
    assert result.quantities == [Decimal(0)] * 3
    assert result.backtest_wape is None
