from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.models import (
    AnnualBudgetLine,
    AnnualBudgetScenario,
    AnnualForecastLine,
    AnnualForecastRun,
    AnnualPortfolioItem,
    AnnualPortfolioVersion,
    Base,
    Dataset,
    DatasetPartition,
    ExtractionRun,
    SalesOrderLine,
    SiteSalesRecord,
    SilverProduct,
)
from app.modules.planning.application.service import (
    AnnualPlanningConflict,
    AnnualPlanningService,
)


class FixtureArtifactReader:
    def __init__(self, artifacts):
        self._artifacts = artifacts

    def iter_records(self, artifact_path):
        yield from self._artifacts[artifact_path]


def test_forecast_seeds_annual_budget_and_keeps_unresolved_accounts_visible():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = Session(engine, expire_on_commit=False)
    now = datetime(2026, 1, 15, tzinfo=timezone.utc)

    session.add_all(
        [
            Dataset(
                report_id=150,
                name="Pedidos",
                extraction_mode="date",
                retention_policy="history",
                description="Histórico de pedidos",
            ),
            Dataset(
                report_id=152,
                name="Produtos",
                extraction_mode="snapshot",
                retention_policy="current",
                description="Cadastro de produtos",
            ),
            Dataset(
                report_id=188,
                name="Clientes",
                extraction_mode="snapshot",
                retention_policy="current",
                description="Cadastro de clientes",
            ),
            Dataset(
                report_id=629,
                name="Vendas do site",
                extraction_mode="date",
                retention_policy="history",
                description="Vendas do site Linea",
            ),
        ]
    )
    run_ids = {
        150: "sales-run",
        152: "product-run",
        188: "customer-run",
        629: "site-run",
    }
    for report_id, run_id in run_ids.items():
        session.add(
            ExtractionRun(
                run_id=run_id,
                report_id=report_id,
                status="completed",
                created_at=now,
            )
        )
    for report_id in (152, 188):
        session.add(
            DatasetPartition(
                report_id=report_id,
                partition_key="current",
                artifact_path=f"report-{report_id}",
                source_run_id=run_ids[report_id],
                row_count=2,
                source_bytes=0,
                artifact_bytes=0,
                updated_at=now,
            )
        )
    session.add_all(
        [
            SilverProduct(
                product_code=code,
                source_run_id=run_ids[152],
                source_row_number=index,
                source_started_at=now,
                source_completed_at=now,
                description=description,
                group_code=group_code,
                category=category,
            )
            for index, (code, description, group_code, category) in enumerate(
                (
                    ("SKU-1", "Produto 1", "GRUPO-1", "CAT-1"),
                    ("SKU-NEW", "Produto sem histórico", None, None),
                    ("SKU-SITE", "Produto site", "GRUPO-1", None),
                ),
                start=1,
            )
        ]
    )

    portfolio = AnnualPortfolioVersion(
        version_id="portfolio-2027",
        target_year=2027,
        version_number=1,
        status="approved",
        created_at=now,
        approved_at=now,
    )
    session.add(portfolio)
    session.add_all(
        [
            AnnualPortfolioItem(
                portfolio_version_id=portfolio.version_id,
                product_code="SKU-1",
                active=True,
                updated_at=now,
            ),
            AnnualPortfolioItem(
                portfolio_version_id=portfolio.version_id,
                product_code="SKU-NEW",
                active=False,
                updated_at=now,
            ),
            AnnualPortfolioItem(
                portfolio_version_id=portfolio.version_id,
                product_code="SKU-SITE",
                active=True,
                updated_at=now,
            ),
        ]
    )

    row_number = 0
    for month_index in range(47):
        order_month = date(2023 + month_index // 12, month_index % 12 + 1, 1)
        for customer_code, store_code, quantity in (
            ("1", "01", month_index + 1),
            ("2", "01", month_index + 2),
            ("3", "01", 5),
        ):
            row_number += 1
            session.add(
                SalesOrderLine(
                    order_date=order_month,
                    source_run_id=run_ids[150],
                    source_row_number=row_number,
                    source_started_at=now,
                    source_completed_at=now,
                    customer_code=customer_code,
                    store_code=store_code,
                    customer_store_key=f"{customer_code}_{store_code}",
                    product_code="SKU-1",
                    quantity_ordered=Decimal(quantity),
                    amount_ordered=Decimal(quantity) * Decimal("10"),
                )
            )
    session.add(
        SiteSalesRecord(
            emission_date=date(2026, 3, 10),
            source_run_id=run_ids[629],
            source_row_number=1,
            source_started_at=now,
            source_completed_at=now,
            product_code="SKU-SITE",
            customer_code="WEB",
            quantity_units=Decimal("3"),
            total_amount_brl=Decimal("30"),
        )
    )
    session.commit()

    artifacts = {
        "report-152": [],
        "report-188": [
            {
                "cod": "1",
                "loja": "01",
                "cgc": "12.345.678/0001-99",
                "razao social": "Cliente empresa",
            },
            {
                "cod": "2",
                "loja": "01",
                "cgc": "123.456.789-01",
                "razao social": "Cliente pessoa",
            },
        ],
    }
    service = AnnualPlanningService(
        session,
        FixtureArtifactReader(artifacts),
        business_date=date(2026, 12, 15),
    )

    candidates = service.product_candidates(2027, "", offset=0, limit=20)
    assert candidates["base_year"] == 2026
    assert candidates["base_period_start"] == "2026-01-01"
    assert candidates["base_period_end"] == "2026-11-30"
    assert {item["product_code"] for item in candidates["items"]} == {
        "SKU-1",
        "SKU-SITE",
    }
    assert candidates["groups"] == [
        {
            "group_code": "GRUPO-1",
            "eligible_count": 2,
            "active_count": 2,
            "eligible_quantity": "990",
            "active_quantity": "990",
            "eligible_value": "9900",
            "active_value": "9900",
            "categories": [
                {
                    "category": "CAT-1",
                    "eligible_count": 1,
                    "active_count": 1,
                    "eligible_quantity": "990",
                    "active_quantity": "990",
                    "eligible_value": "9900",
                    "active_value": "9900",
                },
                {
                    "category": None,
                    "eligible_count": 1,
                    "active_count": 1,
                    "eligible_quantity": "0",
                    "active_quantity": "0",
                    "eligible_value": "0",
                    "active_value": "0",
                },
            ],
        }
    ]
    first_page = service.product_candidates(2027, "", offset=0, limit=1)
    assert first_page["total"] == 2
    assert first_page["groups"] == candidates["groups"]
    filtered_candidates = service.product_candidates(
        2027, "", offset=0, limit=20, group_code="GRUPO-1", category=""
    )
    assert [item["product_code"] for item in filtered_candidates["items"]] == [
        "SKU-SITE"
    ]
    assert filtered_candidates["groups"] == candidates["groups"]
    site_candidate = next(
        item for item in candidates["items"] if item["product_code"] == "SKU-SITE"
    )
    assert Decimal(site_candidate["report_629_quantity"]) == Decimal("3")
    assert Decimal(site_candidate["report_150_quantity"]) == 0
    sales_candidate = next(
        item for item in candidates["items"] if item["product_code"] == "SKU-1"
    )
    assert Decimal(sales_candidate["report_150_amount"]) == Decimal("9900")

    result = service.run_annual_forecast(2027)

    assert result["forecast_lines"] == 24
    assert result["latest_forecast"]["products_without_history"] == 1
    assert result["latest_forecast"]["unresolved_account_count"] == 1
    assert result["latest_forecast"]["unresolved_row_count"] == 47
    assert len(
        session.scalars(
            select(AnnualForecastLine).where(
                AnnualForecastLine.forecast_run_id
                == result["latest_forecast"]["forecast_run_id"]
            )
        ).all()
    ) == 24
    budget = session.scalar(
        select(AnnualBudgetScenario).where(
            AnnualBudgetScenario.target_year == 2027
        )
    )
    assert budget is not None
    assert len(
        session.scalars(
            select(AnnualBudgetLine).where(
                AnnualBudgetLine.budget_id == budget.budget_id
            )
        ).all()
    ) == 24
    budget_page = service.budget_lines(2027, offset=0, limit=10)
    assert budget_page["total_pairs"] == 2
    assert {item["customer_tax_id_type"] for item in budget_page["items"]} == {
        "CPF",
        "CNPJ",
    }

    first_group = budget_page["items"][0]
    first_month = first_group["months"][0]
    service.update_budget_lines(
        2027,
        [
            {
                "product_code": first_group["product_code"],
                "customer_tax_id_type": first_group["customer_tax_id_type"],
                "customer_tax_id": first_group["customer_tax_id"],
                "target_month": date.fromisoformat(first_month["month"]),
                "budget_quantity": Decimal("99"),
            }
        ],
    )
    refreshed_budget = service.budget_lines(2027, offset=0, limit=10)
    changed_group = next(
        item
        for item in refreshed_budget["items"]
        if item["customer_tax_id"] == first_group["customer_tax_id"]
    )
    assert Decimal(changed_group["months"][0]["budget_quantity"]) == Decimal("99")
    stale_portfolio = AnnualPortfolioVersion(
        version_id="portfolio-2027-v2",
        target_year=2027,
        version_number=2,
        status="draft",
        created_at=now,
    )
    session.add(stale_portfolio)
    session.flush()
    with pytest.raises(AnnualPlanningConflict, match="desatualizado"):
        service.update_budget_lines(
            2027,
            [
                {
                    "product_code": first_group["product_code"],
                    "customer_tax_id_type": first_group["customer_tax_id_type"],
                    "customer_tax_id": first_group["customer_tax_id"],
                    "target_month": date.fromisoformat(first_month["month"]),
                    "budget_quantity": Decimal("99"),
                }
            ],
        )
    with pytest.raises(AnnualPlanningConflict, match="desatualizado"):
        service.approve_budget(2027)
    session.delete(stale_portfolio)
    session.commit()
    assert service.approve_budget(2027)["latest_budget"]["status"] == "approved"

    session.close()
    engine.dispose()


def test_portfolio_aggregates_are_page_independent_and_save_scope_operations():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = Session(engine, expire_on_commit=False)
    now = datetime(2026, 12, 15, tzinfo=timezone.utc)
    session.add_all(
        [
            Dataset(
                report_id=150,
                name="Pedidos",
                extraction_mode="date",
                retention_policy="history",
                description="Histórico de pedidos",
            ),
            Dataset(
                report_id=152,
                name="Produtos",
                extraction_mode="snapshot",
                retention_policy="current",
                description="Cadastro de produtos",
            ),
        ]
    )
    session.add_all(
        [
            ExtractionRun(
                run_id="sales-run",
                report_id=150,
                status="completed",
                created_at=now,
            ),
            ExtractionRun(
                run_id="product-run",
                report_id=152,
                status="completed",
                created_at=now,
            ),
        ]
    )
    session.add(
        DatasetPartition(
            report_id=152,
            partition_key="current",
            artifact_path="products",
            source_run_id="product-run",
            row_count=3,
            source_bytes=0,
            artifact_bytes=0,
            updated_at=now,
        )
    )
    session.add_all(
        [
            SilverProduct(
                product_code=code,
                source_run_id="product-run",
                source_row_number=index,
                source_started_at=now,
                source_completed_at=now,
                description=description,
                group_code=group_code,
                category=category,
            )
            for index, (code, description, group_code, category) in enumerate(
                (
                    ("SKU-A", "Produto A", "G1", "Z-BIG"),
                    ("SKU-B", "Produto B", "G1", "Z-BIG"),
                    ("SKU-C", "Produto C", "G1", "A-SMALL"),
                    ("SKU-HIGH", "Produto com maior valor", "Z-HIGH", "Z-HIGH"),
                ),
                start=1,
            )
        ]
    )
    session.add_all(
        [
            SalesOrderLine(
                order_date=date(2026, 3, 1),
                source_run_id="sales-run",
                source_row_number=index,
                source_started_at=now,
                source_completed_at=now,
                product_code=code,
                quantity_ordered=Decimal(quantity),
                amount_ordered=Decimal(value),
            )
            for index, (code, quantity, value) in enumerate(
                (
                    ("SKU-A", "100", "1000"),
                    ("SKU-B", "200", "3000"),
                    ("SKU-C", "1000", "500"),
                    ("SKU-HIGH", "10", "6000"),
                ),
                start=1,
            )
        ]
    )
    session.commit()
    service = AnnualPlanningService(
        session,
        FixtureArtifactReader({"products": []}),
        business_date=date(2026, 12, 15),
    )

    page = service.product_candidates(2027, "", offset=0, limit=1)
    assert page["total"] == 4
    assert len(page["items"]) == 1
    assert page["items"][0]["product_code"] == "SKU-HIGH"
    assert page["groups"][0]["group_code"] == "Z-HIGH"
    group = page["groups"][1]
    assert group["group_code"] == "G1"
    assert group["eligible_quantity"] == "1300"
    assert group["eligible_value"] == "4500"
    assert group["active_count"] == 3
    assert group["active_quantity"] == "1300"
    assert group["active_value"] == "4500"
    assert group["categories"][0]["category"] == "Z-BIG"
    assert group["categories"][0]["eligible_value"] == "4000"

    group_page = service.product_candidates(
        2027,
        "",
        offset=0,
        limit=3,
        group_code="G1",
    )
    assert [item["product_code"] for item in group_page["items"]] == [
        "SKU-B",
        "SKU-A",
        "SKU-C",
    ]

    service.save_portfolio_operations(
        2027,
        [
            {"kind": "segment", "group_code": "G1", "active": True},
            {
                "kind": "category",
                "group_code": "G1",
                "category": "A-SMALL",
                "active": False,
            },
            {"kind": "product", "product_code": "SKU-B", "active": False},
        ],
    )

    updated = service.product_candidates(2027, "", offset=0, limit=4)
    assert updated["groups"][0]["group_code"] == "Z-HIGH"
    updated_group = updated["groups"][1]
    assert updated_group["active_count"] == 1
    assert updated_group["active_quantity"] == "100"
    assert updated_group["active_value"] == "1000"
    active_codes = {
        item.product_code
        for item in session.scalars(
            select(AnnualPortfolioItem).where(AnnualPortfolioItem.active.is_(True))
        ).all()
    }
    assert active_codes == {"SKU-A", "SKU-HIGH"}

    session.close()
    engine.dispose()
