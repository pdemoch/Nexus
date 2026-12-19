import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any
from uuid import uuid4

from sqlalchemy import and_, func, insert, or_, select
from sqlalchemy.orm import Session

from app.models import (
    AnnualBudgetLine,
    AnnualBudgetScenario,
    AnnualForecastCustomer,
    AnnualForecastLine,
    AnnualForecastRun,
    AnnualPortfolioItem,
    AnnualPortfolioVersion,
    DatasetPartition,
    ExtractionRun,
    SilverProduct,
    SalesOrderLine,
    SiteSalesRecord,
)
from app.modules.bronze.application.datasets import ArtifactReader
from app.modules.planning.application.forecasting import (
    ALGORITHM_VERSION,
    FORECAST_HORIZON_MONTHS,
    forecast_monthly_series,
)


class AnnualPlanningError(RuntimeError):
    status_code = 422


class AnnualPlanningConflict(AnnualPlanningError):
    status_code = 409


class AnnualPlanningDataUnavailable(AnnualPlanningError):
    status_code = 409


class AnnualPlanningNotFound(AnnualPlanningError):
    status_code = 404


@dataclass(frozen=True)
class CustomerIdentity:
    tax_id_type: str
    tax_id: str
    name: str


@dataclass
class ProductSeries:
    first_month: date
    monthly_quantity: dict[date, Decimal] = field(default_factory=dict)


@dataclass(frozen=True)
class ProductCatalogEntry:
    description: str
    group_code: str | None
    category: str | None


def _decimal_text(value: Decimal | int) -> str:
    return format(Decimal(value).normalize(), "f")


class AnnualPlanningService:
    SALES_REPORT_ID = 150
    PRODUCT_REPORT_ID = 152
    CUSTOMER_REPORT_ID = 188
    BATCH_SIZE = 1000

    def __init__(
        self,
        session: Session,
        artifact_reader: ArtifactReader,
        business_date: date,
    ) -> None:
        self._session = session
        self._artifact_reader = artifact_reader
        self._business_date = business_date

    def overview(self, target_year: int) -> dict[str, Any]:
        portfolio = self._latest_portfolio(target_year)
        budget = self._latest_budget(target_year)
        active_products = 0
        if portfolio is not None:
            active_products = int(
                self._session.scalar(
                    select(func.count())
                    .select_from(AnnualPortfolioItem)
                    .where(
                        AnnualPortfolioItem.portfolio_version_id
                        == portfolio.version_id,
                        AnnualPortfolioItem.active.is_(True),
                    )
                )
                or 0
            )

        forecast = self._session.scalar(
            select(AnnualForecastRun)
            .where(AnnualForecastRun.target_year == target_year)
            .order_by(AnnualForecastRun.created_at.desc())
            .limit(1)
        )
        return {
            "target_year": target_year,
            "portfolio": (
                {
                    "version_id": portfolio.version_id,
                    "version_number": portfolio.version_number,
                    "status": portfolio.status,
                    "active_products": active_products,
                    "created_at": portfolio.created_at.isoformat(),
                    "approved_at": (
                        portfolio.approved_at.isoformat()
                        if portfolio.approved_at
                        else None
                    ),
                }
                if portfolio
                else None
            ),
            "latest_forecast": (
                {
                    "forecast_run_id": forecast.forecast_run_id,
                    "portfolio_version_id": forecast.portfolio_version_id,
                    "status": forecast.status,
                    "cutoff_month": forecast.cutoff_month.isoformat(),
                    "line_count": forecast.line_count,
                    "products_without_history": forecast.products_without_history,
                    "unresolved_account_count": forecast.unresolved_account_count,
                    "unresolved_row_count": forecast.unresolved_row_count,
                    "unresolved_quantity": str(forecast.unresolved_quantity),
                    "unresolved_accounts": forecast.unresolved_accounts,
                    "created_at": forecast.created_at.isoformat(),
                }
                if forecast
                else None
            ),
            "latest_budget": (
                {
                    "budget_id": budget.budget_id,
                    "portfolio_version_id": budget.portfolio_version_id,
                    "forecast_run_id": budget.forecast_run_id,
                    "version_number": budget.version_number,
                    "status": budget.status,
                    "created_at": budget.created_at.isoformat(),
                    "approved_at": (
                        budget.approved_at.isoformat()
                        if budget.approved_at
                        else None
                    ),
                }
                if budget
                else None
            ),
        }

    def product_candidates(
        self,
        target_year: int,
        search: str,
        offset: int,
        limit: int,
        group_code: str | None = None,
        category: str | None = None,
    ) -> dict[str, Any]:
        order_metrics, site_metrics, base_start, base_end = (
            self._portfolio_movement_metrics(target_year)
        )
        eligible_codes = set(order_metrics) | set(site_metrics)
        products, _ = self._read_product_catalog(eligible_codes)
        for code in eligible_codes:
            products.setdefault(code, ProductCatalogEntry(code, None, None))

        portfolio = self._latest_portfolio(target_year)
        decisions = {}
        if portfolio is not None:
            decisions = {
                item.product_code: item
                for item in self._session.scalars(
                    select(AnnualPortfolioItem).where(
                        AnnualPortfolioItem.portfolio_version_id
                        == portfolio.version_id
                    )
                ).all()
            }

        normalized_search = search.casefold().strip()
        candidates = []
        groups: dict[str | None, dict[str, Any]] = {}
        for code, product in products.items():
            decision = decisions.get(code)
            active = bool(decision.active) if decision else portfolio is None
            order = order_metrics.get(code, {})
            site = site_metrics.get(code, {})
            quantity = order.get("quantity") or Decimal(0)
            value = order.get("amount") or Decimal(0)
            group = groups.setdefault(
                product.group_code,
                {
                    "group_code": product.group_code,
                    "eligible_count": 0,
                    "active_count": 0,
                    "eligible_quantity": Decimal(0),
                    "active_quantity": Decimal(0),
                    "eligible_value": Decimal(0),
                    "active_value": Decimal(0),
                    "categories": {},
                },
            )
            group["eligible_count"] += 1
            group["active_count"] += int(active)
            group["eligible_quantity"] += quantity
            group["eligible_value"] += value
            if active:
                group["active_quantity"] += quantity
                group["active_value"] += value
            category_summary = group["categories"].setdefault(
                product.category,
                {
                    "category": product.category,
                    "eligible_count": 0,
                    "active_count": 0,
                    "eligible_quantity": Decimal(0),
                    "active_quantity": Decimal(0),
                    "eligible_value": Decimal(0),
                    "active_value": Decimal(0),
                },
            )
            category_summary["eligible_count"] += 1
            category_summary["active_count"] += int(active)
            category_summary["eligible_quantity"] += quantity
            category_summary["eligible_value"] += value
            if active:
                category_summary["active_quantity"] += quantity
                category_summary["active_value"] += value

            searchable = (
                f"{code} {product.description or ''} "
                f"{product.group_code or ''} {product.category or ''}"
            ).casefold()
            if normalized_search and normalized_search not in searchable:
                continue
            if group_code is not None and (
                product.group_code != (group_code or None)
            ):
                continue
            if category is not None and product.category != (category or None):
                continue
            candidates.append(
                {
                    "product_code": code,
                    "description": product.description,
                    "group_code": product.group_code,
                    "category": product.category,
                    "active": active,
                    "reason": decision.reason if decision else None,
                    "report_150_quantity": str(order.get("quantity", Decimal(0))),
                    "report_150_amount": _decimal_text(
                        order.get("amount", Decimal(0))
                    ),
                    "report_150_active_months": order.get("active_months", 0),
                    "report_629_quantity": str(site.get("quantity", Decimal(0))),
                    "report_629_active_months": site.get("active_months", 0),
                    "last_movement_date": max(
                        (
                            value
                            for value in (
                                order.get("last_date"),
                                site.get("last_date"),
                            )
                            if value
                        ),
                        default=None,
                    ),
                }
            )
        candidates.sort(
            key=lambda item: (
                -Decimal(item["report_150_amount"]),
                -Decimal(item["report_150_quantity"]),
                -Decimal(item["report_629_quantity"]),
                item["product_code"],
            )
        )
        group_summaries = [
            {
                **group,
                "eligible_quantity": _decimal_text(group["eligible_quantity"]),
                "active_quantity": _decimal_text(group["active_quantity"]),
                "eligible_value": _decimal_text(group["eligible_value"]),
                "active_value": _decimal_text(group["active_value"]),
                "categories": sorted(
                    [
                        {
                            **category,
                            "eligible_quantity": _decimal_text(
                                category["eligible_quantity"]
                            ),
                            "active_quantity": _decimal_text(
                                category["active_quantity"]
                            ),
                            "eligible_value": _decimal_text(
                                category["eligible_value"]
                            ),
                            "active_value": _decimal_text(
                                category["active_value"]
                            ),
                        }
                        for category in group["categories"].values()
                    ],
                    key=lambda item: (
                        -Decimal(item["eligible_value"]),
                        -Decimal(item["eligible_quantity"]),
                        item["category"] is None,
                        item["category"] or "",
                    ),
                ),
            }
            for group in groups.values()
        ]
        group_summaries.sort(
            key=lambda item: (
                -Decimal(item["eligible_value"]),
                -Decimal(item["eligible_quantity"]),
                item["group_code"] is None,
                item["group_code"] or "",
            )
        )
        return {
            "target_year": target_year,
            "base_year": target_year - 1,
            "base_period_start": base_start.isoformat(),
            "base_period_end": (
                (base_end - timedelta(days=1)).isoformat()
                if base_end > base_start
                else None
            ),
            "portfolio_version": (
                portfolio.version_number if portfolio else None
            ),
            "groups": group_summaries,
            "total": len(candidates),
            "offset": offset,
            "limit": limit,
            "items": candidates[offset : offset + limit],
        }

    def _portfolio_movement_metrics(
        self,
        target_year: int,
    ) -> tuple[
        dict[str, dict[str, Any]],
        dict[str, dict[str, Any]],
        date,
        date,
    ]:
        base_start = date(target_year - 1, 1, 1)
        base_end_month = min(
            self._last_closed_month(),
            date(target_year - 1, 12, 1),
        )
        base_end = _add_months(base_end_month, 1)
        if base_end <= base_start:
            return {}, {}, base_start, base_start

        order_month = self._month_expression(SalesOrderLine.order_date)
        order_metrics_statement = (
            select(
                SalesOrderLine.product_code,
                func.coalesce(func.sum(SalesOrderLine.quantity_ordered), 0),
                func.coalesce(func.sum(SalesOrderLine.amount_ordered), 0),
                func.count(func.distinct(order_month)),
                func.max(SalesOrderLine.order_date),
            )
            .where(
                SalesOrderLine.order_date >= base_start,
                SalesOrderLine.order_date < base_end,
                SalesOrderLine.quantity_ordered > 0,
                SalesOrderLine.product_code.is_not(None),
            )
            .group_by(SalesOrderLine.product_code)
        )
        order_metrics = {
            code: {
                "quantity": quantity,
                "amount": amount,
                "active_months": int(active_months or 0),
                "last_date": (
                    last_date.isoformat() if last_date else None
                ),
            }
            for code, quantity, amount, active_months, last_date in (
                self._session.execute(order_metrics_statement).all()
            )
            if code
        }
        site_month = self._month_expression(SiteSalesRecord.emission_date)
        site_metrics_statement = (
            select(
                SiteSalesRecord.product_code,
                func.coalesce(func.sum(SiteSalesRecord.quantity_units), 0),
                func.count(func.distinct(site_month)),
                func.max(SiteSalesRecord.emission_date),
            )
            .where(
                SiteSalesRecord.emission_date >= base_start,
                SiteSalesRecord.emission_date < base_end,
                SiteSalesRecord.quantity_units > 0,
                SiteSalesRecord.product_code.is_not(None),
            )
            .group_by(SiteSalesRecord.product_code)
        )
        site_metrics = {
            code: {
                "quantity": quantity,
                "active_months": int(active_months or 0),
                "last_date": last_date.isoformat() if last_date else None,
            }
            for code, quantity, active_months, last_date in (
                self._session.execute(site_metrics_statement).all()
            )
            if code
        }
        return order_metrics, site_metrics, base_start, base_end

    def _eligible_portfolio_codes(self, target_year: int) -> set[str]:
        order_metrics, site_metrics, _, _ = self._portfolio_movement_metrics(
            target_year
        )
        return set(order_metrics) | set(site_metrics)

    def save_portfolio_items(
        self,
        target_year: int,
        items: list[dict[str, Any]],
    ) -> dict[str, Any]:
        if not items:
            raise AnnualPlanningError("Informe ao menos um SKU para atualizar.")
        known_products = self._eligible_portfolio_codes(target_year)
        return self._save_portfolio_items(target_year, items, known_products)

    def save_portfolio_operations(
        self,
        target_year: int,
        operations: list[dict[str, Any]],
    ) -> dict[str, Any]:
        if not operations:
            raise AnnualPlanningError(
                "Informe ao menos uma alteração de portfólio."
            )

        known_products = self._eligible_portfolio_codes(target_year)
        products, _ = self._read_product_catalog(known_products)
        for code in known_products:
            products.setdefault(code, ProductCatalogEntry(code, None, None))

        current = self._latest_portfolio(target_year)
        baseline = {code: current is None for code in known_products}
        current_items: dict[str, AnnualPortfolioItem] = {}
        if current is not None:
            current_items = {
                item.product_code: item
                for item in self._session.scalars(
                    select(AnnualPortfolioItem).where(
                        AnnualPortfolioItem.portfolio_version_id
                        == current.version_id
                    )
                ).all()
            }
            for code, item in current_items.items():
                if code in baseline:
                    baseline[code] = bool(item.active)
        active = dict(baseline)

        products_by_group: dict[str | None, list[str]] = {}
        products_by_category: dict[tuple[str | None, str | None], list[str]] = {}
        for code, product in products.items():
            products_by_group.setdefault(product.group_code, []).append(code)
            products_by_category.setdefault(
                (product.group_code, product.category), []
            ).append(code)

        touched_codes: set[str] = set()
        for operation in operations:
            kind = operation.get("kind")
            if kind == "product":
                code = operation["product_code"]
                if code not in known_products:
                    raise AnnualPlanningError(
                        f"SKU(s) não encontrados no cadastro 152 nem no "
                        f"histórico 150: {code}."
                    )
                matched_codes = [code]
            elif kind == "segment":
                matched_codes = products_by_group.get(
                    operation.get("group_code"), []
                )
            elif kind == "category":
                matched_codes = products_by_category.get(
                    (operation.get("group_code"), operation.get("category")),
                    [],
                )
            else:
                raise AnnualPlanningError(
                    "A solicitação contém uma alteração de portfólio inválida."
                )

            if not matched_codes:
                raise AnnualPlanningError(
                    "O segmento ou a categoria não contém produtos elegíveis."
                )

            for code in matched_codes:
                active[code] = operation["active"]
                touched_codes.add(code)

        changed_items = [
            {
                "product_code": code,
                "active": active[code],
                "reason": (
                    current_items[code].reason
                    if code in current_items
                    else None
                ),
            }
            for code in touched_codes
            if active[code] != baseline[code]
        ]
        if not changed_items:
            return self.overview(target_year)
        return self._save_portfolio_items(
            target_year,
            changed_items,
            known_products,
        )

    def _save_portfolio_items(
        self,
        target_year: int,
        items: list[dict[str, Any]],
        known_products: set[str],
    ) -> dict[str, Any]:
        if not items:
            raise AnnualPlanningError("Informe ao menos um SKU para atualizar.")
        if len({item["product_code"] for item in items}) != len(items):
            raise AnnualPlanningError("A lista contém SKUs duplicados.")

        unknown = sorted(
            {
                item["product_code"]
                for item in items
                if item["product_code"] not in known_products
            }
        )
        if unknown:
            raise AnnualPlanningError(
                f"SKU(s) não encontrados no cadastro 152 nem no histórico 150: "
                f"{', '.join(unknown[:10])}."
            )

        current = self._latest_portfolio(target_year)
        if current is None:
            version = AnnualPortfolioVersion(
                version_id=str(uuid4()),
                target_year=target_year,
                version_number=1,
                status="draft",
                created_at=_utc_now(),
            )
            self._session.add(version)
            self._session.flush()
            self._session.add_all(
                [
                    AnnualPortfolioItem(
                        portfolio_version_id=version.version_id,
                        product_code=code,
                        active=True,
                        updated_at=_utc_now(),
                    )
                    for code in known_products
                ]
            )
            self._session.flush()
        elif current.status == "approved":
            version = AnnualPortfolioVersion(
                version_id=str(uuid4()),
                target_year=target_year,
                version_number=current.version_number + 1,
                status="draft",
                created_at=_utc_now(),
            )
            self._session.add(version)
            self._session.flush()
            previous_items = self._session.scalars(
                select(AnnualPortfolioItem).where(
                    AnnualPortfolioItem.portfolio_version_id
                    == current.version_id
                )
            ).all()
            self._session.add_all(
                [
                    AnnualPortfolioItem(
                        portfolio_version_id=version.version_id,
                        product_code=item.product_code,
                        active=item.active,
                        reason=item.reason,
                        updated_at=_utc_now(),
                    )
                    for item in previous_items
                    if item.product_code in known_products
                ]
            )
            self._session.flush()
        else:
            version = current
            stale_items = self._session.scalars(
                select(AnnualPortfolioItem).where(
                    AnnualPortfolioItem.portfolio_version_id
                    == version.version_id,
                    AnnualPortfolioItem.active.is_(True),
                )
            ).all()
            for stale_item in stale_items:
                if stale_item.product_code not in known_products:
                    stale_item.active = False
                    stale_item.reason = (
                        stale_item.reason
                        or "Sem movimentação no ano-base do ciclo."
                    )
                    stale_item.updated_at = _utc_now()

        item_codes = {item["product_code"] for item in items}
        existing_items = {
            stored.product_code: stored
            for stored in self._session.scalars(
                select(AnnualPortfolioItem).where(
                    AnnualPortfolioItem.portfolio_version_id
                    == version.version_id,
                    AnnualPortfolioItem.product_code.in_(item_codes),
                )
            ).all()
        }
        new_items = []
        for item in items:
            stored = existing_items.get(item["product_code"])
            if stored is None:
                new_items.append(
                    AnnualPortfolioItem(
                        portfolio_version_id=version.version_id,
                        product_code=item["product_code"],
                        active=item["active"],
                        reason=item.get("reason"),
                        updated_at=_utc_now(),
                    )
                )
            else:
                stored.active = item["active"]
                stored.reason = item.get("reason")
                stored.updated_at = _utc_now()
        self._session.add_all(new_items)
        self._session.commit()
        return self.overview(target_year)

    def approve_portfolio(self, target_year: int) -> dict[str, Any]:
        portfolio = self._latest_portfolio(target_year)
        if portfolio is None or portfolio.status != "draft":
            raise AnnualPlanningConflict(
                "Não existe uma versão de portfólio em rascunho para aprovar."
            )
        active_count = int(
            self._session.scalar(
                select(func.count())
                .select_from(AnnualPortfolioItem)
                .where(
                    AnnualPortfolioItem.portfolio_version_id
                    == portfolio.version_id,
                    AnnualPortfolioItem.active.is_(True),
                )
            )
            or 0
        )
        if active_count == 0:
            raise AnnualPlanningError(
                "Ative ao menos um SKU antes de aprovar o portfólio."
            )
        active_codes = set(
            self._session.scalars(
                select(AnnualPortfolioItem.product_code).where(
                    AnnualPortfolioItem.portfolio_version_id
                    == portfolio.version_id,
                    AnnualPortfolioItem.active.is_(True),
                )
            ).all()
        )
        stale_codes = active_codes - self._eligible_portfolio_codes(target_year)
        if stale_codes:
            raise AnnualPlanningConflict(
                "O portfólio contém SKU(s) sem movimentação no ano-base atual: "
                f"{', '.join(sorted(stale_codes)[:10])}."
            )
        portfolio.status = "approved"
        portfolio.approved_at = _utc_now()
        self._session.commit()
        return self.overview(target_year)

    def run_annual_forecast(self, target_year: int) -> dict[str, Any]:
        if target_year <= self._business_date.year:
            raise AnnualPlanningError(
                "O orçamento anual deve apontar para um ano futuro."
            )
        portfolio = self._latest_portfolio(target_year)
        if portfolio is None or portfolio.status != "approved":
            raise AnnualPlanningConflict(
                "Aprove o portfólio do ano antes de gerar o forecast."
            )
        active_codes = self._session.scalars(
            select(AnnualPortfolioItem.product_code).where(
                AnnualPortfolioItem.portfolio_version_id == portfolio.version_id,
                AnnualPortfolioItem.active.is_(True),
            )
        ).all()
        if not active_codes:
            raise AnnualPlanningError(
                "O portfólio aprovado não contém SKUs ativos."
            )
        stale_codes = set(active_codes) - self._eligible_portfolio_codes(target_year)
        if stale_codes:
            raise AnnualPlanningConflict(
                "O portfólio aprovado contém SKU(s) fora do conjunto vendido no "
                f"ano-base: {', '.join(sorted(stale_codes)[:10])}."
            )

        customer_path, customer_run_id = self._snapshot_partition(
            self.CUSTOMER_REPORT_ID
        )
        _, product_run_id = self._read_product_catalog(set(active_codes))
        cutoff_month = self._last_closed_month()
        cutoff_exclusive = _add_months(cutoff_month, 1)
        target_start = date(target_year, 1, 1)
        lead_months = _months_between(cutoff_month, target_start)
        if lead_months < 1:
            raise AnnualPlanningError(
                "O primeiro mês previsto precisa ser posterior ao corte histórico."
            )

        sales_run_ids = sorted(
            set(
                self._session.scalars(
                    select(SalesOrderLine.source_run_id)
                    .where(
                        SalesOrderLine.product_code.in_(active_codes),
                        SalesOrderLine.order_date < cutoff_exclusive,
                    )
                    .distinct()
                ).all()
            )
        )
        if not sales_run_ids:
            raise AnnualPlanningDataUnavailable(
                "Não há histórico Silver do report 150 até o último mês fechado."
            )
        invalid_quantity_count = int(
            self._session.scalar(
                select(func.count())
                .select_from(SalesOrderLine)
                .where(
                    SalesOrderLine.product_code.in_(active_codes),
                    SalesOrderLine.order_date < cutoff_exclusive,
                    or_(
                        SalesOrderLine.quantity_ordered.is_(None),
                        SalesOrderLine.quantity_ordered < 0,
                    ),
                )
            )
            or 0
        )
        if invalid_quantity_count:
            raise AnnualPlanningDataUnavailable(
                f"O histórico possui {invalid_quantity_count} linha(s) ativa(s) "
                "com qtpedido nulo ou negativo; corrija a qualidade da origem "
                "antes de gerar a previsão."
            )

        account_keys = {
            (code.strip(), store.strip())
            for code, store in self._session.execute(
                select(
                    SalesOrderLine.customer_code,
                    SalesOrderLine.store_code,
                )
                .where(
                    SalesOrderLine.product_code.in_(active_codes),
                    SalesOrderLine.order_date < cutoff_exclusive,
                    SalesOrderLine.customer_code.is_not(None),
                    SalesOrderLine.store_code.is_not(None),
                )
                .distinct()
            ).all()
            if code and store and code.strip() and store.strip()
        }
        customer_map = self._load_customer_map(customer_path, account_keys)
        tax_id_accounts: dict[tuple[str, str], set[tuple[str, str]]] = defaultdict(set)
        customer_names: dict[tuple[str, str], str] = {}
        for account_key, identity in customer_map.items():
            if identity is None:
                continue
            tax_key = (identity.tax_id_type, identity.tax_id)
            tax_id_accounts[tax_key].add(account_key)
            customer_names.setdefault(tax_key, identity.name)

        month_expression = self._month_expression()
        aggregate_statement = (
            select(
                SalesOrderLine.product_code,
                SalesOrderLine.customer_code,
                SalesOrderLine.store_code,
                month_expression.label("order_month"),
                func.count(),
                func.coalesce(func.sum(SalesOrderLine.quantity_ordered), 0),
            )
            .where(
                SalesOrderLine.product_code.in_(active_codes),
                SalesOrderLine.order_date < cutoff_exclusive,
            )
            .group_by(
                SalesOrderLine.product_code,
                SalesOrderLine.customer_code,
                SalesOrderLine.store_code,
                month_expression,
            )
            .order_by(
                SalesOrderLine.product_code,
                SalesOrderLine.customer_code,
                SalesOrderLine.store_code,
                month_expression,
            )
        )

        forecast_run_id = str(uuid4())
        now = _utc_now()
        run = AnnualForecastRun(
            forecast_run_id=forecast_run_id,
            portfolio_version_id=portfolio.version_id,
            target_year=target_year,
            cutoff_month=cutoff_month,
            algorithm_version=ALGORITHM_VERSION,
            status="completed",
            line_count=0,
            products_without_history=0,
            unresolved_account_count=0,
            unresolved_row_count=0,
            unresolved_quantity=Decimal(0),
            unresolved_accounts=[],
            source_customer_snapshot_run_id=customer_run_id,
            source_product_snapshot_run_id=product_run_id,
            source_sales_run_ids=sales_run_ids,
            created_at=now,
        )
        self._session.add(run)
        self._session.flush()

        customer_rows = [
            {
                "forecast_run_id": forecast_run_id,
                "customer_tax_id_type": tax_type,
                "customer_tax_id": tax_id,
                "customer_name": customer_names[(tax_type, tax_id)],
                "account_count": len(account_keys_for_tax),
            }
            for (tax_type, tax_id), account_keys_for_tax in tax_id_accounts.items()
        ]
        if customer_rows:
            self._session.execute(insert(AnnualForecastCustomer), customer_rows)

        latest_budget_version = self._session.scalar(
            select(func.max(AnnualBudgetScenario.version_number)).where(
                AnnualBudgetScenario.target_year == target_year
            )
        )
        old_drafts = self._session.scalars(
            select(AnnualBudgetScenario).where(
                AnnualBudgetScenario.target_year == target_year,
                AnnualBudgetScenario.status == "draft",
            )
        ).all()
        for old_draft in old_drafts:
            old_draft.status = "superseded"
        budget = AnnualBudgetScenario(
            budget_id=str(uuid4()),
            target_year=target_year,
            version_number=(latest_budget_version or 0) + 1,
            status="draft",
            portfolio_version_id=portfolio.version_id,
            forecast_run_id=forecast_run_id,
            created_at=now,
        )
        self._session.add(budget)
        self._session.flush()

        line_count = 0
        unresolved_accounts: dict[tuple[str | None, str | None], dict[str, Any]] = {}
        forecast_batch = []
        budget_batch = []
        current_product: str | None = None
        product_series: dict[
            tuple[str, str], ProductSeries
        ] = {}
        forecasted_products: set[str] = set()

        def flush_product(product_code: str | None) -> None:
            nonlocal line_count
            if product_code is None:
                return
            for (tax_type, tax_id), series in product_series.items():
                forecasted_products.add(product_code)
                values = _monthly_values(series, cutoff_month)
                result = forecast_monthly_series(
                    values,
                    horizon=FORECAST_HORIZON_MONTHS,
                    lead_months=lead_months,
                    first_month_index=_absolute_month_index(series.first_month),
                )
                for month_offset, quantity in enumerate(result.quantities):
                    target_month = _add_months(target_start, month_offset)
                    forecast_record = {
                        "forecast_run_id": forecast_run_id,
                        "product_code": product_code,
                        "customer_tax_id_type": tax_type,
                        "customer_tax_id": tax_id,
                        "target_month": target_month,
                        "forecast_quantity": quantity,
                        "selected_model": result.model,
                        "backtest_wape": result.backtest_wape,
                        "history_month_count": len(values),
                    }
                    forecast_batch.append(forecast_record)
                    budget_batch.append(
                        {
                            "budget_id": budget.budget_id,
                            "product_code": product_code,
                            "customer_tax_id_type": tax_type,
                            "customer_tax_id": tax_id,
                            "target_month": target_month,
                            "forecast_quantity": quantity,
                            "budget_quantity": quantity,
                            "updated_at": now,
                        }
                    )
                    line_count += 1
                    if len(forecast_batch) >= self.BATCH_SIZE:
                        self._session.execute(
                            insert(AnnualForecastLine), forecast_batch
                        )
                        self._session.execute(
                            insert(AnnualBudgetLine), budget_batch
                        )
                        forecast_batch.clear()
                        budget_batch.clear()
            product_series.clear()

        result = self._session.execute(
            aggregate_statement.execution_options(stream_results=True)
        ).yield_per(self.BATCH_SIZE)
        for (
            product_code,
            customer_code,
            store_code,
            month_value,
            row_count,
            quantity,
        ) in result:
            if product_code != current_product:
                flush_product(current_product)
                current_product = product_code

            account_key = (
                (customer_code.strip(), store_code.strip())
                if customer_code and store_code
                else None
            )
            identity = customer_map.get(account_key) if account_key else None
            if identity is None:
                unresolved_key = (customer_code, store_code)
                unresolved = unresolved_accounts.setdefault(
                    unresolved_key,
                    {
                        "customer_code": customer_code,
                        "store_code": store_code,
                        "row_count": 0,
                        "quantity": Decimal(0),
                    },
                )
                unresolved["row_count"] += int(row_count)
                unresolved["quantity"] += Decimal(str(quantity))
                continue

            tax_key = (identity.tax_id_type, identity.tax_id)
            series = product_series.get(tax_key)
            order_month = _month_start(month_value)
            if series is None:
                series = ProductSeries(first_month=order_month)
                product_series[tax_key] = series
            elif order_month < series.first_month:
                series.first_month = order_month
            series.monthly_quantity[order_month] = (
                series.monthly_quantity.get(order_month, Decimal(0))
                + Decimal(str(quantity))
            )

        flush_product(current_product)
        if forecast_batch:
            self._session.execute(insert(AnnualForecastLine), forecast_batch)
            self._session.execute(insert(AnnualBudgetLine), budget_batch)

        if line_count == 0:
            raise AnnualPlanningDataUnavailable(
                "Os SKUs ativos não têm séries históricas com CPF/CNPJ resolvido."
            )

        run.line_count = line_count
        run.products_without_history = len(set(active_codes) - forecasted_products)
        run.unresolved_account_count = len(unresolved_accounts)
        run.unresolved_row_count = sum(
            int(item["row_count"]) for item in unresolved_accounts.values()
        )
        run.unresolved_quantity = sum(
            (item["quantity"] for item in unresolved_accounts.values()),
            Decimal(0),
        )
        run.unresolved_accounts = [
            {
                **item,
                "quantity": str(item["quantity"]),
            }
            for item in unresolved_accounts.values()
        ]
        self._session.commit()
        return {
            **self.overview(target_year),
            "budget_seeded": True,
            "forecast_lines": line_count,
            "cutoff_month": cutoff_month.isoformat(),
            "target_months": FORECAST_HORIZON_MONTHS,
            "unresolved_accounts": run.unresolved_accounts,
        }

    def budget_lines(
        self,
        target_year: int,
        offset: int,
        limit: int,
    ) -> dict[str, Any]:
        budget = self._latest_budget(target_year)
        if budget is None:
            raise AnnualPlanningNotFound(
                "Ainda não existe orçamento anual gerado para este ciclo."
            )
        pairs = (
            select(
                AnnualBudgetLine.product_code,
                AnnualBudgetLine.customer_tax_id_type,
                AnnualBudgetLine.customer_tax_id,
            )
            .where(AnnualBudgetLine.budget_id == budget.budget_id)
            .group_by(
                AnnualBudgetLine.product_code,
                AnnualBudgetLine.customer_tax_id_type,
                AnnualBudgetLine.customer_tax_id,
            )
            .order_by(
                AnnualBudgetLine.product_code,
                AnnualBudgetLine.customer_tax_id_type,
                AnnualBudgetLine.customer_tax_id,
            )
            .offset(offset)
            .limit(limit)
            .subquery()
        )
        rows = self._session.execute(
            select(
                AnnualBudgetLine,
                AnnualForecastCustomer.customer_name,
            )
            .join(
                pairs,
                and_(
                    AnnualBudgetLine.product_code == pairs.c.product_code,
                    AnnualBudgetLine.customer_tax_id_type
                    == pairs.c.customer_tax_id_type,
                    AnnualBudgetLine.customer_tax_id == pairs.c.customer_tax_id,
                ),
            )
            .join(
                AnnualForecastCustomer,
                and_(
                    AnnualForecastCustomer.forecast_run_id
                    == budget.forecast_run_id,
                    AnnualForecastCustomer.customer_tax_id_type
                    == AnnualBudgetLine.customer_tax_id_type,
                    AnnualForecastCustomer.customer_tax_id
                    == AnnualBudgetLine.customer_tax_id,
                ),
            )
            .where(AnnualBudgetLine.budget_id == budget.budget_id)
            .order_by(
                AnnualBudgetLine.product_code,
                AnnualBudgetLine.customer_tax_id_type,
                AnnualBudgetLine.customer_tax_id,
                AnnualBudgetLine.target_month,
            )
        ).all()
        product_catalog, _ = self._read_product_catalog(
            {line.product_code for line, _ in rows}
        )
        grouped: dict[tuple[str, str, str], dict[str, Any]] = {}
        for line, customer_name in rows:
            key = (
                line.product_code,
                line.customer_tax_id_type,
                line.customer_tax_id,
            )
            item = grouped.setdefault(
                key,
                {
                    "product_code": line.product_code,
                    "product_description": (
                        product_catalog[line.product_code].description
                        if line.product_code in product_catalog
                        else line.product_code
                    ),
                    "customer_tax_id_type": line.customer_tax_id_type,
                    "customer_tax_id": line.customer_tax_id,
                    "customer_name": customer_name,
                    "months": [],
                },
            )
            item["months"].append(
                {
                    "month": line.target_month.isoformat(),
                    "forecast_quantity": str(line.forecast_quantity),
                    "budget_quantity": str(line.budget_quantity),
                }
            )

        total_pairs = int(
            self._session.scalar(
                select(func.count())
                .select_from(
                    select(
                        AnnualBudgetLine.product_code,
                        AnnualBudgetLine.customer_tax_id_type,
                        AnnualBudgetLine.customer_tax_id,
                    )
                    .where(AnnualBudgetLine.budget_id == budget.budget_id)
                    .group_by(
                        AnnualBudgetLine.product_code,
                        AnnualBudgetLine.customer_tax_id_type,
                        AnnualBudgetLine.customer_tax_id,
                    )
                    .subquery()
                )
            )
            or 0
        )
        return {
            "target_year": target_year,
            "budget_id": budget.budget_id,
            "version_number": budget.version_number,
            "status": budget.status,
            "total_pairs": total_pairs,
            "offset": offset,
            "limit": limit,
            "items": list(grouped.values()),
        }

    def update_budget_lines(
        self,
        target_year: int,
        items: list[dict[str, Any]],
    ) -> dict[str, Any]:
        budget = self._latest_budget(target_year)
        if budget is None:
            raise AnnualPlanningNotFound(
                "Ainda não existe orçamento anual para este ciclo."
            )
        self._ensure_budget_is_current(budget)
        if budget.status != "draft":
            raise AnnualPlanningConflict(
                "Somente um orçamento em rascunho pode ser alterado."
            )
        if not items:
            raise AnnualPlanningError("Informe ao menos uma linha para atualizar.")
        if len(items) > 500:
            raise AnnualPlanningError(
                "Atualize no máximo 500 células por solicitação."
            )
        keys = [
            (
                budget.budget_id,
                item["product_code"],
                item["customer_tax_id_type"],
                item["customer_tax_id"],
                item["target_month"],
            )
            for item in items
        ]
        if len(set(keys)) != len(keys):
            raise AnnualPlanningError(
                "A solicitação contém linhas orçamentárias duplicadas."
            )
        for item, key in zip(items, keys):
            if item["target_month"].year != target_year:
                raise AnnualPlanningError(
                    "A linha informada está fora do ano do ciclo."
                )
            stored = self._session.get(AnnualBudgetLine, key)
            if stored is None:
                raise AnnualPlanningNotFound(
                    "Uma ou mais linhas não pertencem ao rascunho atual."
                )
            stored.budget_quantity = item["budget_quantity"]
            stored.updated_at = _utc_now()
        self._session.commit()
        return self.budget_lines(target_year, 0, 100)

    def approve_budget(self, target_year: int) -> dict[str, Any]:
        budget = self._latest_budget(target_year)
        if budget is None or budget.status != "draft":
            raise AnnualPlanningConflict(
                "Não existe um orçamento em rascunho para aprovar."
            )
        self._ensure_budget_is_current(budget)
        line_count = int(
            self._session.scalar(
                select(func.count())
                .select_from(AnnualBudgetLine)
                .where(AnnualBudgetLine.budget_id == budget.budget_id)
            )
            or 0
        )
        if line_count == 0:
            raise AnnualPlanningError(
                "Não é possível aprovar um orçamento sem linhas."
            )
        budget.status = "approved"
        budget.approved_at = _utc_now()
        self._session.commit()
        return self.overview(target_year)

    def _latest_portfolio(
        self,
        target_year: int,
    ) -> AnnualPortfolioVersion | None:
        return self._session.scalar(
            select(AnnualPortfolioVersion)
            .where(AnnualPortfolioVersion.target_year == target_year)
            .order_by(AnnualPortfolioVersion.version_number.desc())
            .limit(1)
        )

    def _latest_budget(self, target_year: int) -> AnnualBudgetScenario | None:
        return self._session.scalar(
            select(AnnualBudgetScenario)
            .where(AnnualBudgetScenario.target_year == target_year)
            .order_by(AnnualBudgetScenario.version_number.desc())
            .limit(1)
        )

    def _ensure_budget_is_current(self, budget: AnnualBudgetScenario) -> None:
        portfolio = self._latest_portfolio(budget.target_year)
        forecast = self._session.scalar(
            select(AnnualForecastRun)
            .where(AnnualForecastRun.target_year == budget.target_year)
            .order_by(AnnualForecastRun.created_at.desc())
            .limit(1)
        )
        if (
            portfolio is None
            or forecast is None
            or budget.portfolio_version_id != portfolio.version_id
            or budget.forecast_run_id != forecast.forecast_run_id
        ):
            raise AnnualPlanningConflict(
                "O orçamento está desatualizado. Gere um novo forecast antes de "
                "alterar ou aprovar esta versão."
            )

    def _last_closed_month(self) -> date:
        previous_day = self._business_date.replace(day=1) - timedelta(days=1)
        return previous_day.replace(day=1)

    def _month_expression(self, date_column=SalesOrderLine.order_date):
        if self._session.get_bind().dialect.name == "postgresql":
            return func.date_trunc("month", date_column)
        return func.strftime("%Y-%m-%d", date_column)

    def _snapshot_partition(self, report_id: int) -> tuple[str, str]:
        row = self._session.execute(
            select(
                DatasetPartition.artifact_path,
                DatasetPartition.source_run_id,
                ExtractionRun.status,
            )
            .join(
                ExtractionRun,
                ExtractionRun.run_id == DatasetPartition.source_run_id,
            )
            .where(
                DatasetPartition.report_id == report_id,
                DatasetPartition.partition_key == "current",
            )
        ).one_or_none()
        if row is None or row.source_run_id is None:
            raise AnnualPlanningDataUnavailable(
                f"O snapshot atual do report {report_id} não está carregado."
            )
        if row.status != "completed":
            raise AnnualPlanningDataUnavailable(
                f"O snapshot atual do report {report_id} não veio de uma "
                "extração concluída."
            )
        return row.artifact_path, row.source_run_id

    def _read_product_catalog(
        self,
        selected_codes: set[str] | None = None,
    ) -> tuple[dict[str, ProductCatalogEntry], str]:
        _, source_run_id = self._snapshot_partition(self.PRODUCT_REPORT_ID)
        catalog_row_count = self._session.scalar(
            select(func.count())
            .select_from(SilverProduct)
            .where(SilverProduct.source_run_id == source_run_id)
        )
        if not catalog_row_count:
            raise AnnualPlanningDataUnavailable(
                "O cadastro de produtos 152 ainda não foi materializado na Silver "
                "ou possui linhagens inconsistentes."
            )
        statement = select(SilverProduct).where(
            SilverProduct.source_run_id == source_run_id
        )
        if selected_codes is not None:
            statement = statement.where(
                SilverProduct.product_code.in_(selected_codes)
            )
        products: dict[str, ProductCatalogEntry] = {}
        for product in self._session.scalars(statement):
            code = product.product_code
            products.setdefault(
                code,
                ProductCatalogEntry(
                    description=product.description or code,
                    group_code=product.group_code,
                    category=product.category,
                ),
            )
        return products, source_run_id

    def _load_customer_map(
        self,
        artifact_path: str,
        relevant_accounts: set[tuple[str, str]],
    ) -> dict[tuple[str, str], CustomerIdentity | None]:
        customer_map: dict[tuple[str, str], CustomerIdentity | None] = {}
        tax_ids_by_account: dict[tuple[str, str], set[tuple[str, str]]] = (
            defaultdict(set)
        )
        names_by_account: dict[tuple[str, str], str] = {}
        for record in self._artifact_reader.iter_records(artifact_path):
            code_value = record.get("cod")
            store_value = record.get("loja")
            if code_value is None or store_value is None:
                continue
            key = (str(code_value).strip(), str(store_value).strip())
            if key not in relevant_accounts:
                continue
            tax_id = re.sub(r"\D", "", str(record.get("cgc") or ""))
            if len(tax_id) == 14:
                tax_id_by_account = ("CNPJ", tax_id)
            elif len(tax_id) == 11:
                tax_id_by_account = ("CPF", tax_id)
            else:
                tax_id_by_account = ("", "")
            if tax_id_by_account[0]:
                tax_ids_by_account[key].add(tax_id_by_account)
            name = (
                str(record.get("razao social") or "").strip()
                or str(record.get("n fantasia") or "").strip()
                or f"{key[0]}/{key[1]}"
            )
            names_by_account.setdefault(key, name)

        for key in relevant_accounts:
            tax_ids = tax_ids_by_account.get(key, set())
            if len(tax_ids) > 1:
                raise AnnualPlanningDataUnavailable(
                    "O snapshot 188 associa uma conta a múltiplos CPF/CNPJ; "
                    f"não é possível gerar o forecast para {key[0]}/{key[1]}."
                )
            if not tax_ids:
                customer_map[key] = None
                continue
            tax_type, tax_id = next(iter(tax_ids))
            customer_map[key] = CustomerIdentity(
                tax_id_type=tax_type,
                tax_id=tax_id,
                name=names_by_account[key],
            )
        return customer_map


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _add_months(month: date, offset: int) -> date:
    month_index = month.year * 12 + month.month - 1 + offset
    return date(month_index // 12, month_index % 12 + 1, 1)


def _months_between(start: date, end: date) -> int:
    return (end.year - start.year) * 12 + end.month - start.month


def _month_start(value: Any) -> date:
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, date):
        return value.replace(day=1)
    if isinstance(value, str):
        return date.fromisoformat(value[:10]).replace(day=1)
    raise AnnualPlanningDataUnavailable(
        "A consulta de histórico retornou um mês em formato inválido."
    )


def _absolute_month_index(month: date) -> int:
    return month.year * 12 + month.month - 1


def _monthly_values(series: ProductSeries, cutoff_month: date) -> list[Decimal]:
    month_count = _months_between(series.first_month, cutoff_month) + 1
    if month_count < 1:
        raise AnnualPlanningDataUnavailable(
            "A série histórica começa depois do mês de corte."
        )
    return [
        series.monthly_quantity.get(_add_months(series.first_month, offset), Decimal(0))
        for offset in range(month_count)
    ]
