from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.modules.bronze.infrastructure.persistence.dataset_repository import (
    SqlAlchemyDatasetRepository,
)
from app.models import Base, Dataset, DatasetPartition, ExtractionRun


def test_overview_returns_latest_run_for_each_report_without_global_limit():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        datasets = [
            Dataset(
                report_id=150,
                name="Pedidos",
                extraction_mode="date",
                retention_policy="history",
                description="Report 150",
                active=True,
            ),
            Dataset(
                report_id=624,
                name="Estoque",
                extraction_mode="snapshot",
                retention_policy="daily_history",
                description="Report 624",
                active=True,
            ),
        ]
        session.add_all(datasets)
        first_run_at = datetime(2026, 12, 1, tzinfo=timezone.utc)
        session.add(
            ExtractionRun(
                run_id="report-150-run",
                report_id=150,
                status="completed",
                created_at=first_run_at,
            )
        )
        session.add_all(
            [
                ExtractionRun(
                    run_id=f"report-624-run-{index:03}",
                    report_id=624,
                    status="completed",
                    created_at=first_run_at + timedelta(minutes=index + 1),
                )
                for index in range(205)
            ]
        )
        session.commit()

        overviews = SqlAlchemyDatasetRepository(session).list_overviews()

    latest_by_report = {overview.report_id: overview.latest_run for overview in overviews}
    assert latest_by_report[150].run_id == "report-150-run"
    assert latest_by_report[624].run_id == "report-624-run-204"
