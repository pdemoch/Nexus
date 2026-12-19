import gzip
import json
from datetime import datetime, timezone
from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.modules.bronze.application.catalog import DATASETS
from app.core.database import get_db
from app.bootstrap.api import app
from app.models import Base, Dataset, DatasetPartition
from app.core.settings import settings


def test_partition_catalog_preview_and_excel_export(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    dataset_definition = next(item for item in DATASETS if item.report_id == 150)
    paths = {
        "2021-02-01": [
            {"id": 1, "descricao": "Pedido 1"},
            {"id": 2, "descricao": "=2+2"},
        ],
        "2021-02-02": [{"id": 3, "descricao": "Pedido 3"}],
    }

    with test_sessions.begin() as session:
        session.add(
            Dataset(
                report_id=dataset_definition.report_id,
                name=dataset_definition.name,
                extraction_mode=dataset_definition.extraction_mode,
                retention_policy=dataset_definition.retention_policy,
                description=dataset_definition.description,
            )
        )
        for partition_key, rows in paths.items():
            relative_path = (
                f"report=150/date={partition_key}.jsonl.gz"
            )
            path = tmp_path / relative_path
            path.parent.mkdir(parents=True, exist_ok=True)
            with gzip.open(path, "wt", encoding="utf-8") as stream:
                for row in rows:
                    stream.write(json.dumps(row) + "\n")
            session.add(
                DatasetPartition(
                    report_id=150,
                    partition_key=partition_key,
                    artifact_path=relative_path,
                    row_count=len(rows),
                    source_bytes=0,
                    artifact_bytes=path.stat().st_size,
                    schema_json={
                        "id": ["integer"],
                        "descricao": ["string"],
                    },
                    updated_at=datetime.now(timezone.utc),
                )
            )

    def override_get_db():
        with test_sessions() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            datasets = client.get("/api/v1/datasets")
            assert datasets.status_code == 200
            assert datasets.json()[0]["report_id"] == 150
            assert datasets.json()[0]["stored_rows"] == 3

            catalog = client.get("/api/v1/datasets/150/partitions")
            assert catalog.status_code == 200
            assert catalog.json()["partition_count"] == 2
            assert catalog.json()["total_rows"] == 3
            assert catalog.json()["oldest_date"] == "2021-02-01"
            assert catalog.json()["newest_date"] == "2021-02-02"

            preview = client.get(
                "/api/v1/datasets/150/rows",
                params={
                    "start_date": "2021-02-01",
                    "end_date": "2021-02-02",
                    "offset": 1,
                    "limit": 2,
                },
            )
            assert preview.status_code == 200
            assert preview.json()["total_rows"] == 3
            assert preview.json()["rows"] == [
                {
                    "extraction_date": "2021-02-01",
                    "data": {"id": 2, "descricao": "=2+2"},
                },
                {
                    "extraction_date": "2021-02-02",
                    "data": {"id": 3, "descricao": "Pedido 3"},
                },
            ]

            missing_period = client.get("/api/v1/datasets/150/rows")
            assert missing_period.status_code == 422

            export = client.get(
                "/api/v1/datasets/150/export.xlsx",
                params={
                    "start_date": "2021-02-01",
                    "end_date": "2021-02-02",
                },
            )
            assert export.status_code == 200
            assert export.headers["content-type"].startswith(
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )
            workbook = load_workbook(BytesIO(export.content), read_only=True)
            rows = list(workbook.active.values)
            assert rows[0] == ("data_extracao", "descricao", "id")
            assert rows[1] == ("2021-02-01", "Pedido 1", 1)
            assert rows[2] == ("2021-02-01", "=2+2", 2)
            assert rows[3] == ("2021-02-02", "Pedido 3", 3)
            assert workbook.active["B3"].data_type == "s"
            workbook.close()
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)
        engine.dispose()
