export const cropIds = ["groundnut", "red_gram", "millets"] as const;
export type CropId = typeof cropIds[number];
export const cropNames: Record<CropId, [string, string]> = {
  groundnut: ["Groundnut", "వేరుశనగ"],
  red_gram: ["Red gram", "కంది"],
  millets: ["Millets", "చిరుధాన్యాలు"],
};
export const unitNames = {
  kg: ["kg", "కిలో"],
  quintal: ["quintal", "క్వింటాలు"],
  tonne: ["tonne", "టన్ను"],
} as const;
export type Unit = keyof typeof unitNames;

export type Assumptions = {
  crop: CropId;
  yield_per_acre: string;
  price_per_unit_rupees: string;
  cost_per_acre_rupees: string;
  additional_expenses_rupees: string;
};
export type ComparisonInput = { area_acres: string; unit: Unit; crops: Assumptions[] };
export type Estimate = {
  crop: CropId;
  production: string;
  revenue_rupees: string;
  base_cultivation_cost_rupees: string;
  total_cultivation_cost_rupees: string;
  profit_rupees: string;
  return_percent: string | null;
  break_even_price_rupees: string | null;
};
export type Comparison = {
  area_acres: string;
  unit: Unit;
  crops: Estimate[];
  highest_profit_rupees: string;
};
export type SavedComparison = { input: ComparisonInput; result: Comparison };
export const comparisonKey = "rv-crop-profitability-v1";

export function decimalLabel(value: string, fixed = false) {
  const [whole, fraction = ""] = value.replace(/^-/, "").split(".");
  const sign = value.startsWith("-") && /[1-9]/.test(value) ? "−" : "";
  const grouped = BigInt(whole).toLocaleString("en-IN");
  const decimals = fixed ? fraction.padEnd(2, "0") : fraction.replace(/0+$/, "");
  return `${sign}${grouped}${decimals ? "." + decimals : ""}`;
}

export function rupees(value: string) {
  const amount = decimalLabel(value, true);
  return amount.startsWith("−") ? `−₹${amount.slice(1)}` : `₹${amount}`;
}
