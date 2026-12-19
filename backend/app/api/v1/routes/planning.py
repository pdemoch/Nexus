from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.v1.planning_dependencies import get_annual_planning_service
from app.api.v1.planning_schemas import (
    BudgetLinesUpdate,
    PortfolioItemsUpdate,
)
from app.modules.planning.application.service import (
    AnnualPlanningError,
    AnnualPlanningService,
)

router = APIRouter(prefix="/api/v1/planning/annual", tags=["annual planning"])


def _raise_http_error(error: AnnualPlanningError) -> None:
    raise HTTPException(status_code=error.status_code, detail=str(error)) from error


@router.get("/{target_year}/overview")
def get_overview(
    target_year: int,
    service: AnnualPlanningService = Depends(get_annual_planning_service),
):
    return service.overview(target_year)


@router.get("/{target_year}/products")
def get_product_candidates(
    target_year: int,
    search: str = Query(default="", max_length=100),
    group_code: str | None = Query(default=None, max_length=100),
    category: str | None = Query(default=None, max_length=100),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    service: AnnualPlanningService = Depends(get_annual_planning_service),
):
    try:
        return service.product_candidates(
            target_year,
            search,
            offset,
            limit,
            group_code,
            category,
        )
    except AnnualPlanningError as error:
        _raise_http_error(error)


@router.put("/{target_year}/portfolio/items")
def update_portfolio_items(
    target_year: int,
    payload: PortfolioItemsUpdate,
    service: AnnualPlanningService = Depends(get_annual_planning_service),
):
    try:
        if payload.operations is not None:
            return service.save_portfolio_operations(
                target_year,
                [operation.model_dump() for operation in payload.operations],
            )
        return service.save_portfolio_items(
            target_year,
            [item.model_dump() for item in payload.items or []],
        )
    except AnnualPlanningError as error:
        _raise_http_error(error)


@router.post("/{target_year}/portfolio/approve")
def approve_portfolio(
    target_year: int,
    service: AnnualPlanningService = Depends(get_annual_planning_service),
):
    try:
        return service.approve_portfolio(target_year)
    except AnnualPlanningError as error:
        _raise_http_error(error)


@router.post("/{target_year}/forecast")
def create_annual_forecast(
    target_year: int,
    service: AnnualPlanningService = Depends(get_annual_planning_service),
):
    try:
        return service.run_annual_forecast(target_year)
    except AnnualPlanningError as error:
        _raise_http_error(error)


@router.get("/{target_year}/budget")
def get_budget(
    target_year: int,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    service: AnnualPlanningService = Depends(get_annual_planning_service),
):
    try:
        return service.budget_lines(target_year, offset, limit)
    except AnnualPlanningError as error:
        _raise_http_error(error)


@router.put("/{target_year}/budget/lines")
def update_budget_lines(
    target_year: int,
    payload: BudgetLinesUpdate,
    service: AnnualPlanningService = Depends(get_annual_planning_service),
):
    try:
        return service.update_budget_lines(
            target_year,
            [
                {
                    **item.model_dump(),
                    "target_month": date(
                        item.target_month.year,
                        item.target_month.month,
                        1,
                    ),
                }
                for item in payload.items
            ],
        )
    except AnnualPlanningError as error:
        _raise_http_error(error)


@router.post("/{target_year}/budget/approve")
def approve_budget(
    target_year: int,
    service: AnnualPlanningService = Depends(get_annual_planning_service),
):
    try:
        return service.approve_budget(target_year)
    except AnnualPlanningError as error:
        _raise_http_error(error)
