import logging
import time
from collections.abc import Callable
from datetime import date, datetime

from app.modules.bronze.application.catalog import DATASETS
from app.modules.bronze.application.run_queue import QueueUnavailable, RunConflict
from app.modules.operations.application.refresh_policy import rolling_refresh_window

logger = logging.getLogger(__name__)

REPORT_IDS = tuple(dataset.report_id for dataset in DATASETS)
SNAPSHOT_REPORT_IDS = tuple(
    dataset.report_id
    for dataset in DATASETS
    if dataset.extraction_mode == "snapshot"
)
INVENTORY_REPORT_IDS = (624, 625)


class SnapshotRefreshScheduler:
    def __init__(
        self,
        enqueue_report: Callable[
            [int, date | None, date | None, date],
            str,
        ],
        interval_seconds: int,
        now: Callable[[], datetime] | None = None,
        refresh_silver: Callable[[], None] | None = None,
    ) -> None:
        if interval_seconds <= 0:
            raise ValueError("O intervalo de atualização deve ser maior que zero.")
        self._enqueue_report = enqueue_report
        self._interval_seconds = interval_seconds
        self._now = now or (lambda: datetime.now().astimezone())
        self._refresh_silver = refresh_silver or (lambda: None)

    def enqueue_cycle(self, today: date | None = None) -> None:
        scheduled_date = today or self._now().date()
        start_date, end_date = rolling_refresh_window(scheduled_date)
        for dataset in DATASETS:
            is_dated = dataset.extraction_mode == "date"
            try:
                run_id = self._enqueue_report(
                    dataset.report_id,
                    start_date if is_dated else None,
                    end_date if is_dated else None,
                    scheduled_date,
                )
            except RunConflict as error:
                logger.info(
                    "Atualização automática do report %s ignorada: %s",
                    dataset.report_id,
                    error,
                )
                continue
            except QueueUnavailable as error:
                logger.error("Atualização automática indisponível: %s", error)
                return

            logger.info(
                "Atualização automática enfileirada: report=%s run_id=%s",
                dataset.report_id,
                run_id,
            )

    def run_forever(self) -> None:
        while True:
            self.run_cycle(self._now())
            time.sleep(self._interval_seconds)

    def run_cycle(self, now: datetime) -> None:
        self._refresh_silver()
        self.enqueue_cycle(now.date())
