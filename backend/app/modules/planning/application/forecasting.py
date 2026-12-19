from dataclasses import dataclass
from decimal import Decimal
from math import fabs


ALGORITHM_VERSION = "seasonal-backtest-v1"
FORECAST_HORIZON_MONTHS = 12


@dataclass(frozen=True)
class SeriesForecast:
    quantities: list[Decimal]
    model: str
    backtest_wape: Decimal | None


def forecast_monthly_series(
    values: list[Decimal],
    horizon: int = FORECAST_HORIZON_MONTHS,
    lead_months: int = 1,
    first_month_index: int = 0,
) -> SeriesForecast:
    if horizon < 1:
        raise ValueError("O horizonte precisa ser positivo.")
    if lead_months < 1:
        raise ValueError("O intervalo até o primeiro mês previsto precisa ser positivo.")
    if any(not value.is_finite() for value in values):
        raise ValueError("A série contém valores não finitos.")
    if any(value < 0 for value in values):
        raise ValueError("A série contém quantidades negativas.")

    history = [float(value) for value in values]
    if not any(history):
        return SeriesForecast(
            quantities=[Decimal(0) for _ in range(horizon)],
            model="zero_demand",
            backtest_wape=None,
        )

    selected_model = _initial_model(history)
    backtest_wape = None
    if len(history) >= 36:
        training = history[:-12]
        validation = history[-12:]
        candidates = [
            "seasonal_naive",
            "seasonal_mean_3y",
            "trailing_mean_12",
        ]
        if _is_intermittent(training):
            candidates.append("croston_sba")
        scored = [
            (
                _score(
                    validation,
                    _predict(
                        training,
                        model,
                        12,
                        first_month_index=first_month_index,
                    ),
                ),
                model,
            )
            for model in candidates
        ]
        score, selected_model = min(scored, key=lambda item: (item[0], item[1]))
        actual_total = sum(validation)
        if actual_total > 0:
            backtest_wape = Decimal(str(round(score, 6)))

    forecast = _predict(
        history,
        selected_model,
        horizon,
        lead_months,
        first_month_index,
    )
    return SeriesForecast(
        quantities=[
            Decimal(str(round(max(0.0, value), 6))) for value in forecast
        ],
        model=selected_model,
        backtest_wape=backtest_wape,
    )


def _initial_model(values: list[float]) -> str:
    if _is_intermittent(values[-24:]):
        return "croston_sba"
    if len(values) >= 24:
        return "seasonal_mean_3y"
    return "trailing_mean_12"


def _is_intermittent(values: list[float]) -> bool:
    nonzero_months = sum(value > 0 for value in values)
    return nonzero_months > 0 and nonzero_months <= max(2, len(values) // 4)


def _predict(
    values: list[float],
    model: str,
    horizon: int,
    lead_months: int = 1,
    first_month_index: int = 0,
) -> list[float]:
    if model == "zero_demand" or not values:
        return [0.0] * horizon
    if model == "seasonal_naive":
        first_target_index = (
            first_month_index + len(values) + lead_months - 1
        )
        forecast = []
        history_end_index = first_month_index + len(values)
        for index in range(first_target_index, first_target_index + horizon):
            seasonal_index = index - 12
            if first_month_index <= seasonal_index < history_end_index:
                forecast.append(values[seasonal_index - first_month_index])
            else:
                same_month_history = [
                    value
                    for offset, value in enumerate(values)
                    if (first_month_index + offset) % 12 == index % 12
                ]
                forecast.append(
                    same_month_history[-1]
                    if same_month_history
                    else _mean(values[-12:])
                )
        return forecast
    if model == "seasonal_mean_3y":
        recent_start = max(0, len(values) - 36)
        recent = values[recent_start:]
        forecast = []
        first_target_index = (
            first_month_index + len(values) + lead_months - 1
        )
        for index in range(first_target_index, first_target_index + horizon):
            same_month = [
                value
                for offset, value in enumerate(
                    recent,
                    start=first_month_index + recent_start,
                )
                if offset % 12 == index % 12
            ]
            forecast.append(
                _mean(same_month) if same_month else _mean(values[-12:])
            )
        return forecast
    if model == "croston_sba":
        estimate = _croston_sba(values)
        return [estimate] * horizon
    if model == "trailing_mean_12":
        mean = _mean(values[-12:])
        return [mean] * horizon
    raise ValueError(f"Modelo estatístico desconhecido: {model}.")


def _croston_sba(values: list[float], alpha: float = 0.1) -> float:
    events = [(index + 1, value) for index, value in enumerate(values) if value > 0]
    if not events:
        return 0.0
    sizes = [value for _, value in events]
    intervals = [events[0][0]]
    intervals.extend(
        current[0] - previous[0]
        for previous, current in zip(events, events[1:])
    )
    average_size = _mean(sizes)
    average_interval = _mean(intervals)
    if average_interval == 0:
        return 0.0
    return max(0.0, (1 - alpha / 2) * average_size / average_interval)


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _score(actual: list[float], predicted: list[float]) -> float:
    absolute_errors = [
        fabs(observed - estimate)
        for observed, estimate in zip(actual, predicted)
    ]
    actual_total = sum(actual)
    if actual_total > 0:
        return sum(absolute_errors) / actual_total
    return _mean(absolute_errors)
