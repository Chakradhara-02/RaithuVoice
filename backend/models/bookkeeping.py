from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field, model_validator

from backend.models.finance import INDIA_TIME
from backend.models.farm import Category, InputModel, Label
from backend.models.management import ID, Paise

BudgetPaise = Annotated[int, Field(strict=True, ge=0, le=10_000_000_000)]


class BudgetLimit(InputModel):
    category: Category | None = None
    amount_paise: BudgetPaise


class ReceiptItem(InputModel):
    product: Label
    quantity: Annotated[Decimal, Field(gt=0, le=1_000_000, decimal_places=3)] | None = None
    unit_price_paise: BudgetPaise | None = None
    total_paise: BudgetPaise
    category: Category
    description_te: Label
    description_en: Label


class ConfirmReceipt(InputModel):
    confirmed: Literal[True]
    season_id: ID
    shop: Label
    invoice_number: Label | None = None
    purchase_date: date
    items: list[ReceiptItem] = Field(min_length=1, max_length=50)
    discount_paise: BudgetPaise
    tax_paise: BudgetPaise
    adjustments_included: bool
    bill_total_paise: Paise

    @model_validator(mode="after")
    def reconcile(self):
        subtotal = sum(item.total_paise for item in self.items)
        if self.purchase_date > datetime.now(INDIA_TIME).date():
            raise ValueError("Purchase date cannot be in the future.")
        expected = subtotal if self.adjustments_included else subtotal - self.discount_paise + self.tax_paise
        if not subtotal or expected != self.bill_total_paise:
            raise ValueError("The line totals and bill adjustments must reconcile exactly to the final amount.")
        return self
