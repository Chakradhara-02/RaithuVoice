import { exactPaise } from "./expense-notebook";
import { rupeeAmount, type Category } from "./farm";
import type { createApi } from "./api";

export type BudgetRow = { category: Category | null; planned_paise: number | null; spent_paise: number; remaining_paise: number | null; overspent_paise: number };
export type BudgetReport = {
  season: { crop: string; name: string }; total: BudgetRow; categories: BudgetRow[];
  months: { month: string; amount_paise: number }[];
  previous: { season: string; spent_paise: number; difference_paise: number; cost_per_acre_rupees: string | null } | null;
  unusual: { category: Category; spent_paise: number; baseline_paise: number }[];
  cost_per_acre_rupees: string | null;
};
export type ScanItem = {
  product: string; quantity: string; unit_price: string; total: string; category: Category;
  description_te: string; description_en: string;
};
export type Draft = { shop: string; invoice_number: string; purchase_date: string; currency: string;
  discount: string; tax: string; bill_total: string; items: ScanItem[] };
export type ReceiptRecord = { id: string; expense_ids: number[]; total_paise: number; receipt: { shop: string; purchase_date: string } };
export type Scan = { state: "scanning" } | { state: "review"; draft: Draft; uncertain: string[]; unreadable: boolean }
  | { state: "confirmed"; saved: ReceiptRecord };
export type ScanList = { id: string; saved: ReceiptRecord | null }[];
export const scanPath = "/farm/receipt-scans";
export const blankItem: ScanItem = { product: "", quantity: "", unit_price: "", total: "", category: "other", description_te: "", description_en: "" };
export const itemFields = [
  ["product", "Product", "వస్తువు"], ["quantity", "Quantity", "పరిమాణం"],
  ["unit_price", "Unit price (₹)", "యూనిట్ ధర (₹)"], ["total", "Line total (₹)", "వరుస మొత్తం (₹)"],
  ["description_te", "Telugu description", "తెలుగు వివరణ"], ["description_en", "English description", "ఆంగ్ల వివరణ"],
] as const;
export const headerFields = [
  ["shop", "Shop", "దుకాణం"], ["invoice_number", "Invoice number", "బిల్లు సంఖ్య"],
  ["purchase_date", "Purchase date (YYYY-MM-DD)", "కొన్న తేదీ (YYYY-MM-DD)"],
  ["discount", "Discount (₹)", "తగ్గింపు (₹)"], ["tax", "Tax (₹)", "పన్ను (₹)"],
  ["bill_total", "Final bill amount (₹)", "బిల్లు మొత్తం (₹)"],
] as const;

export function receiptMath(draft: Draft, included: boolean) {
  const subtotal = draft.items.reduce((sum, item) => sum + exactPaise(item.total), 0);
  const expected = subtotal + (included ? 0 : exactPaise(draft.tax) - exactPaise(draft.discount));
  return { expected, billed: exactPaise(draft.bill_total),
    ready: draft.items.length > 0 && draft.items.every((item) => rupeeAmount.test(item.total) && item.product.trim()
      && (!item.unit_price || rupeeAmount.test(item.unit_price)))
      && [draft.tax, draft.discount].every((amount) => !amount || rupeeAmount.test(amount))
      && expected > 0 && expected === exactPaise(draft.bill_total) };
}

export function receiptBody(draft: Draft, seasonId: number, included: boolean) {
  return { confirmed: true, season_id: seasonId, shop: draft.shop, invoice_number: draft.invoice_number.trim() || null,
    purchase_date: draft.purchase_date, tax_paise: exactPaise(draft.tax), discount_paise: exactPaise(draft.discount),
    bill_total_paise: exactPaise(draft.bill_total), adjustments_included: included,
    items: draft.items.map((item) => ({ product: item.product, quantity: item.quantity || null,
      unit_price_paise: item.unit_price ? exactPaise(item.unit_price) : null, total_paise: exactPaise(item.total),
      category: item.category, description_en: item.description_en.trim() || item.product,
      description_te: item.description_te.trim() || ("కొనుగోలు · " + item.product).slice(0, 80) })) };
}

export async function watchScan(api: ReturnType<typeof createApi>, id: string, signal: AbortSignal): Promise<Scan | undefined> {
  for (let attempt = 0; attempt < 24 && !signal.aborted; attempt += 1) {
    const scan = await api.request<Scan>(scanPath + "/" + id);
    if (signal.aborted) return;
    if (scan.state !== "scanning") return scan;
    await new Promise((resolve) => setTimeout(resolve, 5000));
  }
  if (!signal.aborted) return { state: "scanning" };
}
