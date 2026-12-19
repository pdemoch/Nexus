from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator


class PortfolioItemInput(BaseModel):
    product_code: str = Field(min_length=1, max_length=100)
    active: bool
    reason: str | None = Field(default=None, max_length=1000)


class PortfolioSegmentOperation(BaseModel):
    kind: Literal["segment"]
    group_code: str | None
    active: bool


class PortfolioCategoryOperation(BaseModel):
    kind: Literal["category"]
    group_code: str | None
    category: str | None
    active: bool


class PortfolioProductOperation(BaseModel):
    kind: Literal["product"]
    product_code: str = Field(min_length=1, max_length=100)
    active: bool
    reason: str | None = Field(default=None, max_length=1000)


PortfolioOperation = Annotated[
    PortfolioSegmentOperation
    | PortfolioCategoryOperation
    | PortfolioProductOperation,
    Field(discriminator="kind"),
]


class PortfolioItemsUpdate(BaseModel):
    items: list[PortfolioItemInput] | None = Field(
        default=None,
        max_length=20000,
    )
    operations: list[PortfolioOperation] | None = Field(
        default=None,
        min_length=1,
        max_length=20000,
    )

    @model_validator(mode="after")
    def require_one_update_shape(self):
        if bool(self.items) == bool(self.operations):
            raise ValueError("Informe itens ou operações de portfólio.")
        return self


class BudgetLineInput(BaseModel):
    product_code: str = Field(min_length=1, max_length=100)
    customer_tax_id_type: str = Field(pattern="^(CNPJ|CPF)$")
    customer_tax_id: str = Field(min_length=11, max_length=14)
    target_month: date
    budget_quantity: Decimal = Field(ge=0, max_digits=18, decimal_places=6)


class BudgetLinesUpdate(BaseModel):
    items: list[BudgetLineInput] = Field(min_length=1, max_length=500)
