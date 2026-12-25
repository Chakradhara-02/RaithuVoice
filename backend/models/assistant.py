from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from backend.models.agriculture import SourceReference
from backend.models.farm import Category, ExpenseInput, FarmProfile, InputModel, Label
from backend.models.profitability import ComparisonInput, ComparisonResult

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1200)]
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class Intent(StrEnum):
    add_expense = "add_expense"
    total_expenses = "total_expenses"
    crop_expenses = "crop_expenses"
    compare_profitability = "compare_profitability"
    update_farm = "update_farm"
    general = "general"


class FarmChanges(InputModel):
    name: Label | None = None
    district: Label | None = None
    area_acres: Short | None = None
    soil_type: Label | None = None
    irrigation_type: Label | None = None
    crops: list[Label] | None = Field(default=None, max_length=20)


class ExtractedIntent(InputModel):
    action: Intent
    crop: Label | None = None
    season: Label | None = None
    category: Category | None = None
    amount_rupees: Short | None = None
    amount_evidence: Short | None = None
    description: Label | None = None
    farm_changes: FarmChanges | None = None
    comparison: ComparisonInput | None = None
    ambiguous_amount: bool = False


class AssistantTurn(InputModel):
    message: Text
    context: list[Text] = Field(default_factory=list, max_length=3)


class ExpenseProposal(InputModel):
    action: Literal["add_expense"]
    expense: ExpenseInput
    crop: Label
    season: Label


class ProfileProposal(InputModel):
    action: Literal["update_farm"]
    previous: FarmProfile | None
    updated: FarmProfile


Proposal = Annotated[ExpenseProposal | ProfileProposal, Field(discriminator="action")]


class ActionPreview(BaseModel):
    id: str
    proposal: Proposal


class ActionDecision(InputModel):
    decision: Literal["confirm", "cancel"]


class AssistantAnswer(BaseModel):
    kind: Literal["reply", "advice", "clarify", "proposal", "comparison", "confirmed", "cancelled"]
    reply: str
    transcript: str | None = None
    language_code: str | None = None
    action: ActionPreview | None = None
    comparison: ComparisonResult | None = None
    comparison_input: ComparisonInput | None = None
    next_page: Literal["/profile", "/expenses", "/profitability"] | None = None
    audio_base64: str | None = None
    audio_content_type: Literal["audio/wav"] = "audio/wav"
    audio_unavailable: bool = False
    sources: list[SourceReference] = Field(default_factory=list)
