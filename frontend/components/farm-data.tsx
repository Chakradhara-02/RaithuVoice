"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";

export const categories = ["seeds", "fertilizer", "labour", "irrigation", "equipment", "transport", "harvesting", "other"] as const;
export type Category = typeof categories[number];
export const categoryNames: Record<Category, [string, string]> = {
  seeds: ["Seeds", "విత్తనాలు"], fertilizer: ["Fertilizer", "ఎరువులు"],
  labour: ["Labour", "కూలీలు"], irrigation: ["Irrigation", "నీటిపారుదల"],
  equipment: ["Equipment", "పరికరాలు"], transport: ["Transport", "రవాణా"],
  harvesting: ["Harvesting", "కోత"], other: ["Other", "ఇతర"],
};
export type Profile = { name: string; district: string; area_acres: string; soil_type: string; irrigation_type: string; crops: string[] };
export type Season = { id: number; name: string; crop: string };
export type Expense = { id: number; description: string; season_id: number; category: Category; amount_paise: number; spent_on: string; crop: string; season: string };
type Total = { label: string; amount_paise: number };
type Data = {
  profile: Profile | null;
  seasons: Season[];
  expenses: Expense[];
  summary: { total_paise: number; by_crop: Total[]; by_category: Total[]; by_season: (Total & { season_id: number; crop: string })[] };
};
type FarmState = {
  data: Data | null;
  error: string;
  refresh: () => Promise<void>;
  mutate: (path: string, method: "POST" | "PUT" | "DELETE", body?: object) => Promise<void>;
};

const FarmContext = createContext<FarmState | null>(null);

export function useFarmData() {
  const context = useContext(FarmContext);
  if (!context) throw new Error("FarmDataProvider is missing");
  return context;
}

async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`/api/farm/${path}`, { cache: "no-store", signal: AbortSignal.timeout(12_000), ...options });
  if (response.status === 204) return undefined as T;
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = payload?.detail;
    const validation = Array.isArray(detail) && detail[0];
    throw new Error(typeof detail === "string" ? detail : validation
      ? `${validation.loc?.slice(1).join(".")}: ${validation.msg}`
      : `Farm API returned HTTP ${response.status}.`);
  }
  return payload as T;
}

let opening: Promise<void> | null = null;
export function openSession() {
  opening ??= api<void>("session", { method: "POST" }).finally(() => { opening = null; });
  return opening;
}

export function FarmDataProvider({ children }: { children: React.ReactNode }) {
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState("");
  const refresh = useCallback(async () => {
    setError("");
    try {
      await openSession();
      setData(await api<Data>("workspace"));
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Farm records could not be loaded.");
    }
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);

  async function mutate(path: string, method: "POST" | "PUT" | "DELETE", body?: object) {
    await openSession();
    await api(path, {
      method,
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
    await refresh();
  }

  return <FarmContext.Provider value={{ data, error, refresh, mutate }}>{children}</FarmContext.Provider>;
}

export function formatPaise(paise: number) {
  const amount = BigInt(paise);
  const positive = amount < 0n ? -amount : amount;
  return `${amount < 0n ? "−" : ""}₹${(positive / 100n).toLocaleString("en-IN")}.${(positive % 100n).toString().padStart(2, "0")}`;
}

export function rupeeInput(paise: number) {
  return formatPaise(paise).replace(/[₹,]/g, "");
}
