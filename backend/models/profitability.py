from decimal import Decimal
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

AreaInput = Annotated[str, StringConstraints(pattern=r"^[0-9]{1,6}(\.[0-9]{1,2})?$")]
YieldInput = Annotated[str, StringConstraints(pattern=r"^[0-9]{1,6}(\.[0-9]{1,3})?$")]
MoneyInput = Annotated[str, StringConstraints(pattern=r"^[0-9]{1,9}(\.[0-9]{1,2})?$")]
MAX_AREA_OR_YIELD = Decimal("100000")
MAX_RUPEES = Decimal("100000000")


class Crop(StrEnum):
    groundnut = "groundnut"
    red_gram = "red_gram"
    millets = "millets"


class Unit(StrEnum):
    kg = "kg"
    quintal = "quintal"
    tonne = "tonne"


class CropAssumptions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    crop: Crop
    yield_per_acre: YieldInput
    price_per_unit_rupees: MoneyInput
    cost_per_acre_rupees: MoneyInput
    additional_expenses_rupees: MoneyInput

    @field_validator("yield_per_acre")
    @classmethod
    def bound_yield(cls, value: str) -> str:
        if Decimal(value) > MAX_AREA_OR_YIELD:
            raise ValueError("Yield per acre must be at most 100,000 units.")
        return value

    @field_validator("price_per_unit_rupees", "cost_per_acre_rupees", "additional_expenses_rupees")
    @classmethod
    def bound_money(cls, value: str) -> str:
        if Decimal(value) > MAX_RUPEES:
            raise ValueError("Enter an amount no greater than ₹100,000,000.")
        return value


class ComparisonInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    area_acres: AreaInput
    unit: Unit
    crops: list[CropAssumptions] = Field(min_length=1, max_length=3)

    @field_validator("area_acres")
    @classmethod
    def bound_area(cls, value: str) -> str:
        if not Decimal("0") < Decimal(value) <= MAX_AREA_OR_YIELD:
            raise ValueError("Farm area must be greater than zero and at most 100,000 acres.")
        return value

    @field_validator("crops")
    @classmethod
    def unique_crops(cls, value: list[CropAssumptions]) -> list[CropAssumptions]:
        if len({crop.crop for crop in value}) != len(value):
            raise ValueError("Each crop may appear only once.")
        return value


class CropEstimate(BaseModel):
    crop: Crop
    production: Decimal
    revenue_rupees: Decimal
    base_cultivation_cost_rupees: Decimal
    total_cultivation_cost_rupees: Decimal
    profit_rupees: Decimal
    return_percent: Decimal | None
    break_even_price_rupees: Decimal | None


class ComparisonResult(BaseModel):
    area_acres: Decimal
    unit: Unit
    crops: list[CropEstimate]
    highest_profit_rupees: Decimal
