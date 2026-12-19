import gzip
from datetime import datetime, timezone

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import (
    Base,
    Dataset,
    DatasetPartition,
    ExtractionRun,
    SilverProduct,
    SilverProductCatalogLoad,
)
from app.modules.bronze.infrastructure.storage.local_jsonl_artifact_reader import (
    LocalJsonlArtifactReader,
)
from app.modules.silver.products.application.materializer import (
    ProductCatalogSilverMaterializer,
)
from app.modules.silver.products.infrastructure.persistence.repository import (
    SqlAlchemyProductCatalogRepository,
)


def test_materializes_product_catalog_with_source_lineage(tmp_path):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    source_time = datetime(2026, 12, 15, 10, tzinfo=timezone.utc)
    artifact_path = "report=152/current.jsonl.gz"
    path = tmp_path / artifact_path
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as stream:
        stream.write(
            '{"Codigo":43001.0,"Descricao":"Adoçante 10x","Cod. Grupo":"G1",'
            '"Categoria":"LINEA"}\n'
        )
        stream.write(
            '{"Codigo":"41001","Descricao":"Adoçante base",'
            '"Cod. Grupo":"G1","Categoria":"LINEA"}\n'
        )

    try:
        with sessions.begin() as session:
            session.add(
                Dataset(
                    report_id=152,
                    name="Cadastro de produtos",
                    extraction_mode="snapshot",
                    retention_policy="current",
                    description="Cadastro de produtos Gobi",
                    active=True,
                )
            )
            session.add(
                ExtractionRun(
                    run_id="product-catalog-run",
                    report_id=152,
                    status="completed",
                    created_at=source_time,
                    started_at=source_time,
                    heartbeat_at=source_time,
                    completed_at=source_time,
                    progress_current=1,
                    progress_total=1,
                    row_count=2,
                    source_bytes=1,
                    artifact_bytes=1,
                    artifact_paths=[artifact_path],
                )
            )
            session.add(
                DatasetPartition(
                    report_id=152,
                    partition_key="current",
                    artifact_path=artifact_path,
                    source_run_id="product-catalog-run",
                    row_count=2,
                    source_bytes=1,
                    artifact_bytes=1,
                    schema_json={},
                    updated_at=source_time,
                )
            )

        repository = SqlAlchemyProductCatalogRepository(sessions)
        materializer = ProductCatalogSilverMaterializer(
            repository,
            LocalJsonlArtifactReader(tmp_path, exact_numbers=True),
        )
        result = materializer.materialize()
        repeated_result = materializer.materialize()
        status = repository.get_status()

        with sessions() as session:
            products = session.scalars(
                select(SilverProduct).order_by(SilverProduct.product_code)
            ).all()
        assert result.source_run_id == "product-catalog-run"
        assert result.row_count == 2
        assert result.source_row_count == 2
        assert result.duplicate_row_count == 0
        assert result.conflicting_product_count == 0
        assert repeated_result == result
        assert status.silver_is_current
        assert status.silver_product_count == 2
        assert [product.product_code for product in products] == ["41001", "43001"]
        ecommerce_product = products[1]
        assert ecommerce_product.description == "Adoçante 10x"
        assert ecommerce_product.group_code == "G1"
        assert ecommerce_product.category == "LINEA"
        assert ecommerce_product.source_row_number == 1
        assert ecommerce_product.source_run_id == "product-catalog-run"
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_catalog_keeps_first_duplicate_and_reports_conflict_and_missing_description(
    tmp_path,
):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    source_time = datetime(2026, 12, 15, 10, tzinfo=timezone.utc)
    artifact_path = "report=152/current.jsonl.gz"
    path = tmp_path / artifact_path
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as stream:
        stream.write(
            '{"Codigo":"43001","Descricao":"Primeiro","Cod. Grupo":"G1",'
            '"Categoria":"LINEA","Tipo":"UN"}\n'
        )
        stream.write(
            '{"Codigo":"43001 ","Descricao":"Segundo","Cod. Grupo":"G1",'
            '"Categoria":"LINEA","Tipo":"CX"}\n'
        )
        stream.write(
            '{"Codigo":"41001","Descricao":" ","Cod. Grupo":"G1",'
            '"Categoria":"LINEA","Tipo":"UN"}\n'
        )

    try:
        with sessions.begin() as session:
            session.add(
                Dataset(
                    report_id=152,
                    name="Cadastro de produtos",
                    extraction_mode="snapshot",
                    retention_policy="current",
                    description="Cadastro de produtos Gobi",
                    active=True,
                )
            )
            session.add(
                ExtractionRun(
                    run_id="duplicate-catalog-run",
                    report_id=152,
                    status="completed",
                    created_at=source_time,
                    started_at=source_time,
                    heartbeat_at=source_time,
                    completed_at=source_time,
                    progress_current=1,
                    progress_total=1,
                    row_count=3,
                    source_bytes=1,
                    artifact_bytes=1,
                    artifact_paths=[artifact_path],
                )
            )
            session.add(
                DatasetPartition(
                    report_id=152,
                    partition_key="current",
                    artifact_path=artifact_path,
                    source_run_id="duplicate-catalog-run",
                    row_count=3,
                    source_bytes=1,
                    artifact_bytes=1,
                    schema_json={},
                    updated_at=source_time,
                )
            )

        repository = SqlAlchemyProductCatalogRepository(sessions)
        materializer = ProductCatalogSilverMaterializer(
            repository,
            LocalJsonlArtifactReader(tmp_path, exact_numbers=True),
        )

        result = materializer.materialize()
        status = repository.get_status()
        with sessions() as session:
            products = session.scalars(
                select(SilverProduct).order_by(SilverProduct.product_code)
            ).all()
            load = session.get(
                SilverProductCatalogLoad,
                "duplicate-catalog-run",
            )

        assert result.row_count == 2
        assert result.source_row_count == 3
        assert result.duplicate_row_count == 1
        assert result.conflicting_product_count == 1
        assert status.silver_is_current
        assert status.silver_duplicate_row_count == 1
        assert status.silver_conflicting_product_count == 1
        assert products[1].description == "Primeiro"
        assert products[1].source_row_number == 1
        assert products[0].description is None
        assert load is not None
        assert load.source_row_count == 3
        assert load.product_count == 2
        assert load.duplicate_row_count == 1
        assert load.conflicting_product_count == 1
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()
