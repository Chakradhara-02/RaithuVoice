from datetime import date
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator

from backend.models.farm import Category, InputModel, Label

ID = Annotated[int, Field(strict=True, gt=0, le=2**63 - 1)]
Paise = Annotated[int, Field(strict=True, gt=0, le=10_000_000_000)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class Plot(InputModel):
    name: Label
    area_hundredths: Annotated[int, Field(strict=True, gt=0, le=10_000_000)]


class Buyer(InputModel):
    name: Label
    contact: Label | None = None


class Financial(InputModel):
    season_id: ID
    category: Label
    amount_paise: Paise
    description_te: Description
    description_en: Description


class Sale(Financial):
    buyer_id: ID
    sale_on: date
    due_on: date | None = None

    @model_validator(mode="after")
    def validate_due_date(self):
        if self.due_on and self.due_on < self.sale_on:
            raise ValueError("Payment cannot be due before the sale.")
        return self


class Income(Financial):
    received_on: date
    sale_id: ID | None = None


class Budget(Financial):
    category: Category
    planned_on: date


class Receipt(InputModel):
    reference: Label
    issued_on: date
    expense_id: ID | None = None
    income_id: ID | None = None

    @model_validator(mode="after")
    def validate_transaction(self):
        if (self.expense_id is None) == (self.income_id is None):
            raise ValueError("Link the receipt to exactly one expense or income record.")
        return self


class InventoryItem(InputModel):
    name: Label
    unit: Label
    quantity_milli: Annotated[int, Field(strict=True, ge=0, le=1_000_000_000_000)]


class Reminder(InputModel):
    title: Label
    due_on: date
    completed: bool = False


class SeasonPlots(InputModel):
    plot_ids: list[ID] = Field(max_length=100)

    @model_validator(mode="after")
    def unique_plots(self):
        if len(set(self.plot_ids)) != len(self.plot_ids):
            raise ValueError("Plot IDs must be unique.")
        return self


class LanguagePreference(InputModel):
    language: Literal["te", "en"]
