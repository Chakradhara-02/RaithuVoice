import { formatPaise } from "./farm";

export type Translate = (en: string, te: string) => string;
export type Unit = "kg" | "quintal" | "tonne";
export const units = ["kg", "quintal", "tonne"] as const;
export const unitLabel = (unit: Unit, t: Translate) => ({
  kg: t("kg", "కిలో"), quintal: t("quintal", "క్వింటాల్"), tonne: t("tonne", "టన్ను"),
})[unit];
export type Buyer = { id: number; name: string; contact?: string | null };
export type SaleDraft = {
  season_id: number; buyer_id?: number; buyer_name?: string; buyer_contact?: string;
  sale_on: string; due_on?: string; quantity: string; unit: Unit; price_paise: number; received_paise: number;
};
export type SaleQuote = {
  sale: SaleDraft; crop: string; season: string; buyer: string; amount_paise: number; pending_paise: number;
};
export type SaleRow = {
  id: number; season_id: number; buyer: string; contact: string | null; crop: string; season: string;
  sale_on: string; due_on: string | null; quantity_milli: number | null; unit: Unit | null; price_paise: number | null;
  amount_paise: number; paid_paise: number; pending_paise: number;
};
export type Payment = { id: number; received_on: string; amount_paise: number };
export type Pending = Pick<SaleRow, "buyer" | "crop" | "season" | "sale_on" | "due_on" | "amount_paise" | "paid_paise" | "pending_paise"> & { sale_id: number };

export function paymentAmountInput(paise: number) {
  const amount = BigInt(paise);
  return (amount / 100n).toString() + "." + (amount % 100n).toString().padStart(2, "0");
}
export type Totals = Record<"sales_paise" | "expenses_paise" | "cash_paise" | "sale_cash_paise" | "pending_paise" | "profit_paise" | "net_cash_paise", number>;
export type RecordedTotals = Totals & { has_profit_records: boolean; includes_open_season: boolean };
export type SeasonActual = RecordedTotals & {
  season_id: number; crop: string; season: string; area_acres: string | null; harvest_kg: string | null; completed: 0 | 1;
  profit_per_acre_rupees: string | null; cost_per_kg_rupees: string | null; cost_per_quintal_rupees: string | null;
  break_even_per_kg_rupees: string | null; break_even_per_quintal_rupees: string | null; return_percent: string | null;
};
export type ActualReport = {
  totals: RecordedTotals; seasons: SeasonActual[]; crops: (RecordedTotals & { label: string })[];
  months: (RecordedTotals & { label: string })[]; whole_season: boolean;
};

export function actualReportPath(start: string, end: string, t: Translate) {
  function validDate(value: string) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(value) || value.startsWith("0000")) return false;
    const parsed = new Date(value + "T00:00:00Z");
    return Number.isFinite(parsed.valueOf()) && parsed.toISOString().slice(0, 10) === value;
  }
  if ((start && !validDate(start)) || (end && !validDate(end)) || (start && end && start > end)) {
    throw new Error(t("Enter a valid date range.", "సరైన తేదీల పరిధి ఇవ్వండి."));
  }
  const query = [start && "start_on=" + start, end && "end_on=" + end].filter(Boolean).join("&");
  return "/farm/reports/actual" + (query ? "?" + query : "");
}

export function actualValue(row: RecordedTotals, key: keyof Totals) {
  return key === "profit_paise" && !row.has_profit_records ? "—" : formatPaise(row[key]);
}

export function actualStatus(row: RecordedTotals, t: Translate) {
  if (!row.has_profit_records) return t("No sales or expenses recorded", "అమ్మకాలు లేదా ఖర్చులు నమోదు కాలేదు");
  return row.includes_open_season ? t("Includes open seasons", "కొనసాగుతున్న సీజన్లు ఉన్నాయి") : "";
}
export type FinanceResult = {
  title: string; scope: string; total_paise: number; start_on: string | null; end_on: string | null;
  rows: { label: string; amount_paise: number }[]; record_count: number; provisional: boolean;
  entries: { id: number; label: string; crop: string; day: string; amount_paise: number }[];
  previous: { start_on: string; end_on: string; amount_paise: number } | null;
};

export function saleDetails(quote: SaleQuote, t: Translate): [string, string][] {
  return [[t("Crop season", "పంట సీజన్"), quote.crop + " / " + quote.season],
    [t("Buyer", "కొనుగోలుదారు"), quote.buyer], [t("Sale date", "అమ్మిన తేదీ"), quote.sale.sale_on],
    ...(quote.sale.buyer_contact ? [[t("Buyer contact", "కొనుగోలుదారు సంప్రదింపు"), quote.sale.buyer_contact] as [string, string]] : []),
    ...(quote.sale.due_on ? [[t("Payment due date", "చెల్లింపు గడువు"), quote.sale.due_on] as [string, string]] : []),
    [t("Quantity", "పరిమాణం"), quote.sale.quantity + " " + unitLabel(quote.sale.unit, t)],
    [t("Unit price", "యూనిట్ ధర"), formatPaise(quote.sale.price_paise)],
    [t("Booked sale", "అమ్మకం విలువ"), formatPaise(quote.amount_paise)],
    [t("Received on sale date", "అమ్మిన రోజున అందినది"), formatPaise(quote.sale.received_paise)],
    [t("Pending", "రావాల్సినది"), formatPaise(quote.pending_paise)]];
}

export function actualColumns(t: Translate): [keyof Totals, string][] {
  return [["expenses_paise", t("Cultivation cost", "సాగు ఖర్చు")],
    ["sales_paise", t("Booked sales", "అమ్మకాల విలువ")], ["profit_paise", t("Recorded profit or loss", "నమోదైన లాభం లేదా నష్టం")],
    ["sale_cash_paise", t("Sales payments received", "అమ్మకాలకు అందిన నగదు")],
    ["cash_paise", t("Total cash received", "అందిన మొత్తం నగదు")],
    ["pending_paise", t("Pending payments now", "ప్రస్తుతం రావాల్సిన చెల్లింపులు")]];
}

export function efficiency(row: SeasonActual, t: Translate): [string, string][] {
  const amount = (value: string | null) => value === null ? "—" : "₹" + value;
  const cost = amount(row.break_even_per_kg_rupees);
  return [[t("Profit per acre", "ఎకరాకు లాభం"), amount(row.profit_per_acre_rupees)],
    [t("Cost per kg", "కిలోకు ఖర్చు"), amount(row.cost_per_kg_rupees)],
    [t("Cost per quintal", "క్వింటాల్‌కు ఖర్చు"), amount(row.cost_per_quintal_rupees)],
    [t("Break-even price per kg", "కిలోకు ఖర్చు తిరిగివచ్చే ధర"), cost],
    [t("Break-even price per quintal", "క్వింటాల్‌కు ఖర్చు తిరిగివచ్చే ధర"), amount(row.break_even_per_quintal_rupees)],
    [t("Return on cultivation cost", "సాగు ఖర్చుపై రాబడి"), row.return_percent === null ? "—" : row.return_percent + "%"]];
}
