from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Area = Annotated[Decimal, Field(gt=0, le=100_000, decimal_places=2)]
Rupees = Annotated[str, StringConstraints(pattern=r"^[0-9]{1,9}(\.[0-9]{1,2})?$")]


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FarmProfile(InputModel):
    name: Label
    district: Label
    area_acres: Area
    soil_type: Label
    irrigation_type: Label
    crops: list[Label] = Field(min_length=1, max_length=20)

    @field_validator("crops")
    @classmethod
    def unique_crops(cls, crops: list[str]) -> list[str]:
        if len({crop.casefold() for crop in crops}) != len(crops):
            raise ValueError("Selected crops must be unique.")
        return crops


class CropSeason(InputModel):
    name: Label
    crop: Label


class SavedSeason(CropSeason):
    id: int


class Category(StrEnum):
    seeds = "seeds"
    fertilizer = "fertilizer"
    labour = "labour"
    irrigation = "irrigation"
    equipment = "equipment"
    transport = "transport"
    harvesting = "harvesting"
    pesticides = "pesticides"
    land_rental = "land_rental"
    electricity = "electricity"
    diesel = "diesel"
    other = "other"


class ExpenseInput(InputModel):
    season_id: Annotated[int, Field(strict=True, gt=0)]
    description: Label
    category: Category
    amount_rupees: Rupees
    spent_on: date
    description_te: Label | None = None
    description_en: Label | None = None

    @field_validator("amount_rupees")
    @classmethod
    def positive_amount(cls, amount: str) -> str:
        if not Decimal("0") < Decimal(amount) <= Decimal("100000000"):
            raise ValueError("Enter an amount between ₹0.01 and ₹100,000,000.")
        return amount


class ExpenseRecord(BaseModel):
    id: int
    season_id: int
    description: str
    category: Category
    amount_paise: int
    spent_on: date
    crop: str
    season: str
    farmer_id: str
    description_te: str
    description_en: str
    created_at: datetime
    creation_time_inferred: bool
    receipt_scan_id: str | None = None


class ExpenseTotal(BaseModel):
    label: str
    amount_paise: int


class SeasonTotal(ExpenseTotal):
    season_id: int
    crop: str


class ExpenseSummary(BaseModel):
    total_paise: int
    by_crop: list[ExpenseTotal]
    by_category: list[ExpenseTotal]
    by_season: list[SeasonTotal]


class FarmWorkspace(BaseModel):
    profile: FarmProfile | None
    seasons: list[SavedSeason]
    expenses: list[ExpenseRecord]
    summary: ExpenseSummary
