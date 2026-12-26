export const categories = ["seeds", "fertilizer", "labour", "irrigation", "equipment", "transport", "harvesting", "pesticides", "land_rental", "electricity", "diesel", "other"] as const;
export type Category = typeof categories[number];
export const categoryNames: Record<Category, [string, string]> = {
  seeds: ["Seeds", "విత్తనాలు"], fertilizer: ["Fertilizers", "ఎరువులు"],
  labour: ["Labour", "కూలీలు"], irrigation: ["Irrigation", "నీటిపారుదల"],
  equipment: ["Machinery", "యంత్రాలు"], transport: ["Transportation", "రవాణా"],
  harvesting: ["Harvesting", "కోత"], pesticides: ["Pesticides", "పురుగుమందులు"],
  land_rental: ["Land rental", "భూమి కౌలు"], electricity: ["Electricity", "విద్యుత్"],
  diesel: ["Diesel", "డీజిల్"], other: ["Other", "ఇతర"],
};
export type Profile = { name: string; district: string; area_acres: string; soil_type: string; irrigation_type: string; crops: string[] };
export type Season = { id: number; name: string; crop: string };
export type Expense = { id: number; description: string; season_id: number; category: Category; amount_paise: number; spent_on: string; crop: string; season: string; description_te: string; description_en: string; receipt_scan_id?: string | null };
export type ExpenseInput = { description: string; season_id: number; category: Category; amount_rupees: string; spent_on: string; description_te?: string; description_en?: string };
type Total = { label: string; amount_paise: number };
export type WorkspaceData = {
  profile: Profile | null;
  seasons: Season[];
  expenses: Expense[];
  summary: { total_paise: number; by_crop: Total[]; by_category: Total[]; by_season: (Total & { season_id: number; crop: string })[] };
};
export type Language = "te" | "en";
export type Pairing = { code: string; expires_in: number };
export type DeviceSession = { access_token: string; expires_in: number };

export const pairingCodePattern = /^[A-Za-z0-9_-]{43}$/;
export const rupeePattern = "[0-9]{1,9}(\\.[0-9]{1,2})?";
export const rupeeAmount = new RegExp("^" + rupeePattern + "$");

export function formatPaise(paise: number) {
  const amount = BigInt(paise);
  const positive = amount < 0n ? -amount : amount;
  return `${amount < 0n ? "−" : ""}₹${(positive / 100n).toLocaleString("en-IN")}.${(positive % 100n).toString().padStart(2, "0")}`;
}
