from datetime import date
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from backend.models.agriculture import SourceReference
from backend.models.farm import Category, ExpenseInput, FarmProfile, InputModel, Label
from backend.models.management import Income, InventoryItem, Reminder
from backend.models.bookkeeping import BudgetLimit
from backend.models.finance import FinancialQuery, SaleDraft, Unit
from backend.models.profitability import ComparisonInput, ComparisonResult

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1200)]
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
ReplyLanguage = Literal["te-IN", "en-IN"]
RequestKey = Annotated[str, StringConstraints(pattern=r"^[a-f0-9-]{32,36}$")]


class Intent(StrEnum):
    add_expense = "add_expense"
    total_expenses = "total_expenses"
    crop_expenses = "crop_expenses"
    compare_profitability = "compare_profitability"
    update_farm = "update_farm"
    add_income = "add_income"
    financial_summary = "financial_summary"
    financial_query = "financial_query"
    record_sale = "record_sale"
    set_budget = "set_budget"
    view_budget = "view_budget"
    add_reminder = "add_reminder"
    list_reminders = "list_reminders"
    add_inventory = "add_inventory"
    list_inventory = "list_inventory"
    general = "general"


class FarmChanges(InputModel):
    name: Label | None = None
    district: Label | None = None
    area_acres: Short | None = None
    soil_type: Label | None = None
    irrigation_type: Label | None = None
    crops: list[Label] | None = Field(default=None, max_length=20)


class ExpenseCandidate(InputModel):
    crop: Label | None = None
    season: Label | None = None
    category: Category | None = None
    amount_rupees: Short | None = None
    amount_evidence: Short | None = None
    description: Label | None = None
    description_te: Label | None = None
    description_en: Label | None = None
    transaction_date: date | None = None
    ambiguous_amount: bool = False


class ExtractedIntent(ExpenseCandidate):
    action: Intent
    farm_changes: FarmChanges | None = None
    comparison: ComparisonInput | None = None
    income_category: Label | None = None
    reminder_title: Label | None = None
    inventory_name: Label | None = None
    inventory_unit: Label | None = None
    inventory_quantity: Short | None = None
    financial_query: FinancialQuery | None = None
    budget_total: bool = False
    sale_quantity: Short | None = None
    sale_quantity_evidence: Short | None = None
    sale_unit: Unit | None = None
    sale_price: Short | None = None
    sale_price_evidence: Short | None = None
    sale_buyer: Label | None = None
    sale_received: Short | None = None
    sale_received_evidence: Short | None = None
    expenses: list[ExpenseCandidate] = Field(default_factory=list, max_length=10)


class AssistantTurn(InputModel):
    message: Text
    context: list[Text] = Field(default_factory=list, max_length=3)
    request_id: RequestKey | None = None
    reply_language: ReplyLanguage = "te-IN"
    narrate: bool = True


class ExpenseProposal(InputModel):
    action: Literal["add_expense"]
    expense: ExpenseInput
    crop: Label
    season: Label


class ProfileProposal(InputModel):
    action: Literal["update_farm"]
    previous: FarmProfile | None
    updated: FarmProfile


class ExpenseBatch(InputModel):
    action: Literal["expense_batch"]
    items: list[ExpenseProposal] = Field(min_length=2, max_length=10)
    total_paise: int


class IncomeProposal(InputModel):
    action: Literal["add_income"]
    income: Income
    crop: Label
    season: Label


class ReminderProposal(InputModel):
    action: Literal["add_reminder"]
    reminder: Reminder


class InventoryProposal(InputModel):
    action: Literal["add_inventory"]
    inventory: InventoryItem


class SaleProposal(InputModel):
    action: Literal["record_sale"]
    sale: SaleDraft
    crop: Label
    season: Label
    buyer: Label
    amount_paise: int
    pending_paise: int


class BudgetProposal(InputModel):
    action: Literal["set_budget"]
    season_id: int
    crop: Label
    season: Label
    limit: BudgetLimit


Proposal = Annotated[
    ExpenseProposal | ExpenseBatch | ProfileProposal | IncomeProposal | ReminderProposal | InventoryProposal | SaleProposal | BudgetProposal,
    Field(discriminator="action"),
]


class ActionPreview(BaseModel):
    id: str
    proposal: Proposal


class ActionDecision(InputModel):
    decision: Literal["confirm", "cancel"]
    reply_language: ReplyLanguage = "te-IN"


    expenses: list[ExpenseInput] | None = Field(default=None, min_length=1, max_length=10)


class AssistantAnswer(BaseModel):
    kind: Literal["reply", "advice", "clarify", "proposal", "comparison", "confirmed", "cancelled"]
    reply: str
    transcript: str | None = None
    language_code: str | None = None
    language_probability: float | None = None
    reply_language: ReplyLanguage = "te-IN"
    action: ActionPreview | None = None
    comparison: ComparisonResult | None = None
    comparison_input: ComparisonInput | None = None
    next_page: Literal["/profile", "/expenses", "/profitability", "/income", "/inventory", "/reports", "/budget"] | None = None
    audio_base64: str | None = None
    audio_content_type: Literal["audio/wav"] = "audio/wav"
    audio_unavailable: bool = False
    sources: list[SourceReference] = Field(default_factory=list)
    financial: dict | None = None
