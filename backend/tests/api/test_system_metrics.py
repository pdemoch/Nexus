from datetime import date, datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.api.v1.routes import system
from app.core.settings import settings
from app.models import Base, Dataset, ExtractionRun


def test_bronze_state_reports_storage_queue_and_disk_capacity(
    tmp_path,
    monkeypatch,
):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(
            Dataset(
                report_id=150,
                name="Pedidos",
                extraction_mode="date",
                retention_policy="history",
                description="Report 150",
                active=True,
            )
        )
        session.commit()

    monkeypatch.setattr(system, "SessionLocal", sessionmaker(bind=engine))
    monkeypatch.setattr(settings, "data_dir", tmp_path)

    state = system.read_bronze_state()

    assert state["artifact_bytes"] == 0
    assert state["active_runs"] == 0
    assert state["queued_runs"] == 0
    assert state["running_runs"] == 0
    assert state["oldest_queued_age_seconds"] == 0
    assert state["stored_rows"] == 0
    assert state["configured_workers"] == settings.worker_replicas
    assert state["pipeline_refresh_seconds"] == settings.pipeline_refresh_seconds
    assert state["disk_free_bytes"] > 0
    assert "database_bytes" not in state


def test_bronze_state_reports_queue_depth_and_oldest_wait(tmp_path, monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    queued_at = datetime.now(timezone.utc) - timedelta(seconds=45)
    with Session(engine) as session:
        session.add_all(
            [
                Dataset(
                    report_id=150,
                    name="Pedidos",
                    extraction_mode="date",
                    retention_policy="history",
                    description="Report 150",
                    active=True,
                ),
                Dataset(
                    report_id=151,
                    name="Pedidos 2",
                    extraction_mode="date",
                    retention_policy="history",
                    description="Report 151",
                    active=True,
                ),
            ]
        )
        session.add_all(
            [
                ExtractionRun(
                    run_id="run-queued",
                    report_id=150,
                    status="queued",
                    created_at=queued_at,
                ),
                ExtractionRun(
                    run_id="run-running",
                    report_id=151,
                    status="running",
                    created_at=queued_at,
                    started_at=queued_at,
                ),
            ]
        )
        session.commit()

    monkeypatch.setattr(system, "SessionLocal", sessionmaker(bind=engine))
    monkeypatch.setattr(settings, "data_dir", tmp_path)

    state = system.read_bronze_state()

    assert state["active_runs"] == 2
    assert state["queued_runs"] == 1
    assert state["running_runs"] == 1
    assert 44 <= state["oldest_queued_age_seconds"] <= 46


def test_stats_exposes_queue_capacity_and_rolling_refresh_window(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(settings, "worker_replicas", 7)
    monkeypatch.setattr(settings, "pipeline_refresh_seconds", 1800)
    monkeypatch.setattr(system, "read_disk_free_bytes", lambda: 1234)
    monkeypatch.setattr(
        system,
        "business_today",
        lambda: date(2026, 12, 16),
    )

    try:
        with Session(engine) as session:
            response = system.get_stats(session)

        assert response["queued_runs"] == 0
        assert response["running_runs"] == 0
        assert response["configured_workers"] == 7
        assert response["disk_free_bytes"] == 1234
        assert response["pipeline_refresh_seconds"] == 1800
        assert response["refresh_window_start"] == "2026-09-01"
        assert response["refresh_window_end"] == "2026-12-16"
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_bronze_freshness_uses_latest_completed_run_per_report(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    successful_at = datetime(2026, 12, 12, tzinfo=timezone.utc)
    with Session(engine) as session:
        session.add_all(
            [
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
        )
        session.add_all(
            [
                ExtractionRun(
                    run_id="run-150-success",
                    report_id=150,
                    status="completed",
                    created_at=successful_at - timedelta(minutes=5),
                    completed_at=successful_at,
                ),
                ExtractionRun(
                    run_id="run-150-failed",
                    report_id=150,
                    status="failed",
                    created_at=successful_at + timedelta(minutes=5),
                    completed_at=successful_at + timedelta(minutes=6),
                ),
            ]
        )
        session.commit()

    monkeypatch.setattr(system, "SessionLocal", sessionmaker(bind=engine))

    freshness = system.read_bronze_freshness()

    assert freshness[150] == successful_at.timestamp()
    assert freshness[624] == 0
