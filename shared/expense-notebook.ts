import { categoryNames, rupeeAmount } from "./farm";
import type { Category, Expense, ExpenseInput } from "./farm";

export type Display = "en" | "te" | "both";
export type Period = "day" | "week" | "month" | "season";
export const displays: [Display, string][] = [["te", "తెలుగు"], ["en", "English"], ["both", "తెలుగు + English"]];
export const periods: [Period, string, string][] = [
  ["day", "Daily", "రోజువారీ"], ["week", "Weekly", "వారానికొకసారి"],
  ["month", "Monthly", "నెలవారీ"], ["season", "Seasonal", "సీజన్ వారీగా"],
];

export function expenseTitle(item: Expense, mode: Display) {
  const { description_te: te, description_en: en, description } = item;
  return (mode === "both" ? [...new Set([te, en].filter(Boolean))].join(" / ") : mode === "te" ? te || en : en || te) || description;
}

export function categoryTitle(category: Category, mode: Display) {
  const [en, te] = categoryNames[category];
  return mode === "both" ? te + " / " + en : mode === "te" ? te : en;
}

export function todayInIndia() {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit",
  }).formatToParts(new Date());
  return ["year", "month", "day"].map((type) => parts.find((part) => part.type === type)?.value).join("-");
}

export function exactPaise(value: string) {
  if (!rupeeAmount.test(value)) return 0;
  const [whole, fraction = ""] = value.split(".");
  return Number(whole) * 100 + Number(fraction.padEnd(2, "0"));
}

export function bilingualExpense(item: ExpenseInput): ExpenseInput {
  const [en, te] = categoryNames[item.category];
  return { ...item, description_en: item.description_en?.trim() || en, description_te: item.description_te?.trim() || te };
}

function group<T>(rows: Expense[], key: (item: Expense) => T) {
  const groups = new Map<T, { total: number; entries: Expense[] }>();
  for (const item of rows) {
    const value = key(item);
    const bucket = groups.get(value) ?? { total: 0, entries: [] };
    bucket.total += item.amount_paise;
    bucket.entries.push(item);
    groups.set(value, bucket);
  }
  return Array.from(groups, ([label, bucket]) => ({ label, ...bucket }));
}

export function expenseNotebook(expenses: Expense[], query: string, category: string, season: string,
                                crop: string, period: Period) {
  const search = query.trim().toLocaleLowerCase();
  const rows = expenses.filter((item) =>
    (!category || item.category === category) && (!season || String(item.season_id) === season) &&
    (!crop || item.crop === crop) &&
    (!search || [item.description, item.description_te, item.description_en, item.crop, item.season,
      ...categoryNames[item.category]].some((value) => value?.toLocaleLowerCase().includes(search))));
  const dateGroup = (item: Expense) => {
    if (period === "season") return item.crop + " / " + item.season;
    if (period === "month") return item.spent_on.slice(0, 7);
    if (period === "week") {
      const day = new Date(item.spent_on + "T00:00:00Z");
      day.setUTCDate(day.getUTCDate() - (day.getUTCDay() + 6) % 7);
      return day.toISOString().slice(0, 10);
    }
    return item.spent_on;
  };
  return { count: rows.length, total: rows.reduce((sum, row) => sum + row.amount_paise, 0),
    days: group(rows, (item) => item.spent_on), periods: group(rows, dateGroup),
    categories: group(rows, (item) => item.category) };
}
