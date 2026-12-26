from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator

from backend.models.farm import Category, InputModel, Label
from backend.models.management import ID, Paise

RequestID = Annotated[str, StringConstraints(pattern=r"^[a-f0-9-]{32,36}$")]
Quantity = Annotated[Decimal, Field(gt=0, le=1_000_000, decimal_places=3)]
Unit = Literal["kg", "quintal", "tonne"]
INDIA_TIME = timezone(timedelta(hours=5, minutes=30))


class SaleDraft(InputModel):
    season_id: ID
    buyer_id: ID | None = None
    buyer_name: Label | None = None
    buyer_contact: Label | None = None
    sale_on: date
    due_on: date | None = None
    quantity: Quantity
    unit: Unit
    price_paise: Paise
    received_paise: Annotated[int, Field(strict=True, ge=0, le=10_000_000_000)] = 0

    @property
    def amount_paise(self) -> int:
        return int((self.quantity * self.price_paise).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    @model_validator(mode="after")
    def valid_sale(self):
        if (self.buyer_id is None) == (self.buyer_name is None):
            raise ValueError("Select a buyer or enter a new buyer name.")
        if self.buyer_contact and not self.buyer_name:
            raise ValueError("Enter contact details for a named new buyer.")
        if not 1 <= self.amount_paise <= 10_000_000_000:
            raise ValueError("Sale value must be between ₹0.01 and ₹100,000,000.")
        if self.received_paise > self.amount_paise:
            raise ValueError("The initial payment cannot exceed the sale value.")
        if self.sale_on > datetime.now(INDIA_TIME).date():
            raise ValueError("A recorded sale cannot have a future date.")
        if self.due_on and self.due_on < self.sale_on:
            raise ValueError("The payment due date cannot precede the sale.")
        return self


class ConfirmedSale(InputModel):
    request_id: RequestID
    confirmed: Literal[True]
    sale: SaleDraft


class PaymentDraft(InputModel):
    request_id: RequestID
    confirmed: Literal[True]
    amount_paise: Paise
    received_on: date

    @model_validator(mode="after")
    def actual_date(self):
        if self.received_on > datetime.now(INDIA_TIME).date():
            raise ValueError("A recorded payment cannot have a future date.")
        return self


class SeasonProduction(InputModel):
    area_acres: Annotated[Decimal, Field(gt=0, le=100_000, decimal_places=2)] | None = None
    harvest_kg: Annotated[Decimal, Field(ge=0, le=100_000_000, decimal_places=3)] | None = None
    completed: bool = False


Period = Literal["all", "today", "yesterday", "this_week", "last_week", "this_month", "last_month", "this_season", "custom"]


class FinancialQuery(InputModel):
    metric: Literal["expenses", "profit", "sales", "cash", "pending"]
    period: Period = "all"
    start_on: date | None = None
    end_on: date | None = None
    category: Category | None = None
    crops: list[Label] = Field(default_factory=list, max_length=6)
    season: Label | None = None
    group_by: Literal["total", "category", "crop", "season", "month"] = "total"
    comparison: Literal["previous_period"] | None = None
    top_only: bool = False
    show_entries: bool = False

    @model_validator(mode="after")
    def valid_filters(self):
        if self.period == "custom":
            if not self.start_on or not self.end_on or self.start_on > self.end_on:
                raise ValueError("Choose a valid inclusive start and end date.")
        elif self.start_on or self.end_on:
            raise ValueError("Explicit dates require a custom period.")
        if self.category and self.metric != "expenses":
            raise ValueError("An expense category can only filter an expense enquiry.")
        return self
