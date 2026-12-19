from datetime import date, datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.modules.bronze.application.catalog import DATASETS
from app.core.database import get_db
from app.bootstrap.api import app
from app.models import (
    Base,
    Dataset,
    ExtractionPartitionComparison,
    ExtractionRun,
)
from app.core.settings import settings


def test_run_api_validates_periods_and_prevents_duplicate_active_reports(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    with test_sessions.begin() as session:
        session.add_all(
            [
                Dataset(
                    report_id=item.report_id,
                    name=item.name,
                    extraction_mode=item.extraction_mode,
                    retention_policy=item.retention_policy,
                    description=item.description,
                )
                for item in DATASETS
            ]
        )

    def override_get_db():
        with test_sessions() as session:
            yield session

    monkeypatch.setattr(settings, "gobi_token", "test-token")
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            missing_period = client.post(
                "/api/v1/runs",
                json={"report_ids": [150]},
            )
            assert missing_period.status_code == 422

            accepted = client.post(
                "/api/v1/runs",
                json={
                    "report_ids": [150],
                    "start_date": "2021-01-01",
                    "end_date": "2021-01-02",
                },
            )
            assert accepted.status_code == 202
            assert accepted.json()["runs"][0]["progress_total"] == 2

            duplicate = client.post(
                "/api/v1/runs",
                json={
                    "report_ids": [150],
                    "start_date": "2021-01-01",
                    "end_date": "2021-01-02",
                },
            )
            assert duplicate.status_code == 409
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_partition_comparison_api_returns_summary_and_paged_details():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    now = datetime.now(timezone.utc)
    with test_sessions.begin() as session:
        session.add(
            Dataset(
                report_id=150,
                name="Pedidos e vendas",
                extraction_mode="date",
                retention_policy="history",
                description="Report Gobi 150",
            )
        )
        session.add(
            ExtractionRun(
                run_id="comparison-run",
                report_id=150,
                status="completed",
                created_at=now,
                progress_current=2,
                progress_total=2,
                row_count=12,
                source_bytes=120,
                artifact_bytes=80,
            )
        )
        session.add_all(
            [
                ExtractionPartitionComparison(
                    run_id="comparison-run",
                    partition_key="2021-01-01",
                    report_id=150,
                    change_status="changed",
                    previous_row_count=5,
                    row_count=7,
                    previous_source_bytes=50,
                    source_bytes=70,
                    previous_artifact_bytes=30,
                    artifact_bytes=40,
                    previous_sha256="a" * 64,
                    content_sha256="b" * 64,
                    compared_at=now,
                ),
                ExtractionPartitionComparison(
                    run_id="comparison-run",
                    partition_key="2021-01-02",
                    report_id=150,
                    change_status="unchanged",
                    previous_row_count=5,
                    row_count=5,
                    previous_source_bytes=50,
                    source_bytes=50,
                    previous_artifact_bytes=30,
                    artifact_bytes=30,
                    previous_sha256="c" * 64,
                    content_sha256="c" * 64,
                    compared_at=now,
                ),
            ]
        )

    def override_get_db():
        with test_sessions() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            response = client.get(
                "/api/v1/runs/comparison-run/partition-comparison?limit=1"
            )
            assert response.status_code == 200
            body = response.json()
            assert body["summary"] == {
                "partitions_compared": 2,
                "new": 0,
                "changed": 1,
                "unchanged": 1,
                "baseline_missing": 0,
                "row_count_delta": 2,
                "source_bytes_delta": 20,
                "artifact_bytes_delta": 10,
            }
            assert len(body["partitions"]) == 1
            assert body["partitions"][0]["status"] == "changed"
            assert body["partitions"][0]["row_count_delta"] == 2
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)
        engine.dispose()
