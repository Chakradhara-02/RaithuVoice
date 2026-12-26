import { categoryNames, type Category } from "./farm";
import { saleDetails, type FinanceResult, type SaleQuote } from "./finance";
import { formatPaise } from "./farm";
import type { ExpenseInput, Profile } from "./farm";

export type ExpensePreview = { action: "add_expense"; crop: string; season: string; expense: ExpenseInput };
export type ProposedAction =
  | ExpensePreview
  | { action: "set_budget"; crop: string; season: string; limit: { category: Category | null; amount_paise: number } }
  | ({ action: "record_sale" } & SaleQuote)
  | { action: "expense_batch"; items: ExpensePreview[]; total_paise: number }
  | { action: "update_farm"; previous: Profile | null; updated: Profile }
  | { action: "add_income"; crop: string; season: string; income: {
      amount_paise: number; category: string; description_te: string; description_en: string; received_on: string;
    } }
  | { action: "add_reminder"; reminder: { title: string; due_on: string } }
  | { action: "add_inventory"; inventory: { name: string; unit: string; quantity_milli: number } };

export type Preview = { id: string; proposal: ProposedAction };
export type Decision = "confirm" | "cancel";
export type ActionState = "pending" | "confirmed" | "cancelled";
export type ReplyLanguage = "te-IN" | "en-IN";

export type AssistantAnswer = {
  kind: "reply" | "advice" | "clarify" | "proposal" | "comparison" | "confirmed" | "cancelled";
  reply: string;
  financial: FinanceResult | null;
  transcript: string | null;
  reply_language: ReplyLanguage;
  language_code: string | null;
  language_probability: number | null;
  action: Preview | null;
  next_page: "/expenses" | "/profile" | "/profitability" | "/income" | "/inventory" | "/reports" | "/budget" | null;
  audio_base64: string | null;
  audio_content_type: "audio/wav";
  audio_unavailable: boolean;
  sources?: { id: string; title: string; institution: string; url: string }[];
};

export function draftExpenses(action: ProposedAction) {
  return action.action === "expense_batch" ? action.items.map((item) => item.expense)
    : action.action === "add_expense" ? [action.expense] : [];
}

export function proposalDetails(action: ProposedAction, t: (en: string, te: string) => string): [string, string][] {
  switch (action.action) {
    case "set_budget":
      return [[t("Crop season", "పంట సీజన్"), action.crop + " / " + action.season],
        [t("Budget category", "బడ్జెట్ వర్గం"), action.limit.category ? t(...categoryNames[action.limit.category]) : t("Total cultivation budget", "మొత్తం సాగు బడ్జెట్")],
        [t("Planned amount", "బడ్జెట్ మొత్తం"), formatPaise(action.limit.amount_paise)]];
    case "record_sale": return saleDetails(action, t);
    case "add_income": {
      const income = action.income;
      return [[t("Crop season", "పంట సీజన్"), action.crop + " / " + action.season],
        [t("Income", "ఆదాయం"), formatPaise(income.amount_paise)], [t("Date", "తేదీ"), income.received_on],
        [t("Category", "వర్గం"), income.category], [t("Description", "వివరణ"), t(income.description_en, income.description_te)]];
    }
    case "add_reminder":
      return [[t("Reminder", "గుర్తుచూపు"), action.reminder.title], [t("Due date", "గడువు"), action.reminder.due_on]];
    case "add_inventory":
      return [[t("Inventory item", "నిల్వ వస్తువు"), action.inventory.name],
        [t("Quantity", "పరిమాణం"), String(action.inventory.quantity_milli / 1000) + " " + action.inventory.unit]];
    case "update_farm": {
      const fields = [
        ["name", t("Farmer name", "రైతు పేరు")], ["district", t("District", "జిల్లా")],
        ["area_acres", t("Area (acres)", "విస్తీర్ణం (ఎకరాలు)")], ["soil_type", t("Soil type", "నేల రకం")],
        ["irrigation_type", t("Irrigation", "నీటిపారుదల")], ["crops", t("Crops", "పంటలు")],
      ] as const;
      return fields.flatMap(([key, label]) => {
        const old = String(action.previous?.[key] ?? "");
        const updated = String(action.updated[key]);
        return old === updated ? [] : [[label, old ? old + " → " + updated : updated]];
      });
    }
    default:
      return [];
  }
}
