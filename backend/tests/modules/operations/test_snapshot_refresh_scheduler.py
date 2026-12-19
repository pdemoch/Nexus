from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from app.bootstrap import scheduler as scheduler_bootstrap
from app.modules.bronze.application.run_queue import QueueUnavailable, RunConflict
from app.modules.operations.application.refresh_policy import rolling_refresh_window
from app.modules.operations.application.snapshot_refresh_scheduler import (
    REPORT_IDS,
    SnapshotRefreshScheduler,
)


def test_refresh_cycle_enqueues_all_reports_with_the_rolling_window():
    enqueued = []
    scheduler = SnapshotRefreshScheduler(
        enqueue_report=lambda report_id, start, end, snapshot_date: enqueued.append(
            (report_id, start, end, snapshot_date)
        )
        or f"run-{report_id}",
        interval_seconds=1800,
    )

    scheduler.enqueue_cycle(date(2026, 12, 16))

    assert [run[0] for run in enqueued] == list(REPORT_IDS)
    assert enqueued[0] == (
        589,
        date(2026, 9, 1),
        date(2026, 12, 16),
        date(2026, 12, 16),
    )
    assert enqueued[8] == (152, None, None, date(2026, 12, 16))
    assert enqueued[-1] == (
        629,
        date(2026, 9, 1),
        date(2026, 12, 16),
        date(2026, 12, 16),
    )


def test_active_report_does_not_block_other_snapshot_refresh():
    attempted = []

    def enqueue(report_id, _start, _end, _snapshot_date):
        attempted.append(report_id)
        if report_id == 589:
            raise RunConflict("already active")
        return "run-625"

    SnapshotRefreshScheduler(enqueue, interval_seconds=1800).enqueue_cycle(
        date(2026, 12, 16)
    )

    assert attempted == list(REPORT_IDS)


def test_missing_gobi_token_stops_the_current_refresh_cycle():
    attempted = []

    def enqueue(report_id, _start, _end, _snapshot_date):
        attempted.append(report_id)
        raise QueueUnavailable("GOBI_TOKEN is not configured")

    SnapshotRefreshScheduler(enqueue, interval_seconds=1800).enqueue_cycle(
        date(2026, 12, 16)
    )

    assert attempted == [589]


def test_refresh_scheduler_rejects_non_positive_interval():
    with pytest.raises(ValueError, match="maior que zero"):
        SnapshotRefreshScheduler(lambda _report_id: "run", interval_seconds=0)


@pytest.mark.parametrize(
    ("today", "expected_start"),
    [
        (date(2026, 12, 16), date(2026, 9, 1)),
        (date(2026, 1, 16), date(2025, 10, 1)),
        (date(2026, 3, 1), date(2025, 12, 1)),
    ],
)
def test_rolling_window_starts_on_first_day_three_months_before(today, expected_start):
    assert rolling_refresh_window(today) == (expected_start, today)


def test_silver_refresh_runs_before_the_next_bronze_cycle():
    operations = []
    scheduler = SnapshotRefreshScheduler(
        enqueue_report=lambda report_id, _start, _end, _snapshot_date: operations.append(
            report_id
        )
        or "run",
        interval_seconds=1800,
        refresh_silver=lambda: operations.append("silver"),
    )

    scheduler.run_cycle(
        datetime(2026, 12, 10, 2, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))
    )

    assert operations == ["silver", *REPORT_IDS]


def test_scheduler_entrypoint_stays_disabled_without_explicit_opt_in(monkeypatch):
    monkeypatch.setattr(
        scheduler_bootstrap.settings,
        "pipeline_scheduler_enabled",
        False,
    )
    monkeypatch.setattr(
        scheduler_bootstrap,
        "configure_telemetry",
        lambda *_args, **_kwargs: pytest.fail("telemetry should not be configured"),
    )
    monkeypatch.setattr(
        scheduler_bootstrap,
        "SnapshotRefreshScheduler",
        lambda **_kwargs: pytest.fail("scheduler should not be constructed"),
    )

    scheduler_bootstrap.main()


def test_scheduler_entrypoint_runs_with_explicit_opt_in(monkeypatch):
    calls = []

    class FakeScheduler:
        def __init__(self, **kwargs):
            calls.append(("scheduler", kwargs))

        def run_forever(self):
            calls.append(("run",))

    monkeypatch.setattr(
        scheduler_bootstrap.settings,
        "pipeline_scheduler_enabled",
        True,
    )
    monkeypatch.setattr(
        scheduler_bootstrap,
        "configure_telemetry",
        lambda service_name: calls.append(("telemetry", service_name)),
    )
    monkeypatch.setattr(
        scheduler_bootstrap,
        "SnapshotRefreshScheduler",
        FakeScheduler,
    )

    scheduler_bootstrap.main()

    assert calls[0] == ("telemetry", "nexus2-snapshot-scheduler")
    assert calls[1][0] == "scheduler"
    assert calls[1][1]["interval_seconds"] == 1800
    assert calls[-1] == ("run",)
