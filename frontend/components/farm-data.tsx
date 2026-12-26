"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";

import { webApi } from "../../shared/api";
import { formatPaise } from "../../shared/farm";
import type { WorkspaceData as Data } from "../../shared/farm";

export { categories, categoryNames, formatPaise } from "../../shared/farm";
export type { Category, Profile, Season, Expense } from "../../shared/farm";

type FarmState = {
  data: Data | null;
  error: string;
  refresh: () => Promise<void>;
  mutate: (path: string, method: "POST" | "PUT" | "DELETE", body?: object, requestId?: string) => Promise<void>;
};

const FarmContext = createContext<FarmState | null>(null);

export function useFarmData() {
  const context = useContext(FarmContext);
  if (!context) throw new Error("FarmDataProvider is missing");
  return context;
}

let opening: Promise<void> | null = null;
export function openSession() {
  opening ??= webApi.openBrowserSession().finally(() => { opening = null; });
  return opening;
}

export function FarmDataProvider({ children }: { children: React.ReactNode }) {
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState("");
  const refresh = useCallback(async () => {
    setError("");
    try {
      await openSession();
      setData(await webApi.workspace());
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Farm records could not be loaded.");
    }
  }, []);

  useEffect(() => {
    const sync = () => { void refresh(); };
    sync();
    window.addEventListener("focus", sync);
    window.addEventListener("online", sync);
    return () => {
      window.removeEventListener("focus", sync);
      window.removeEventListener("online", sync);
    };
  }, [refresh]);

  async function mutate(path: string, method: "POST" | "PUT" | "DELETE", body?: object, requestId?: string) {
    await openSession();
    await webApi.request(`/farm/${path}`, {
      method,
      headers: {
        ...(body && { "Content-Type": "application/json" }),
        ...(requestId && { "Idempotency-Key": requestId }),
      },
      body: body ? JSON.stringify(body) : undefined,
    });
    await refresh();
  }

  return <FarmContext.Provider value={{ data, error, refresh, mutate }}>{children}</FarmContext.Provider>;
}

export function rupeeInput(paise: number) {
  return formatPaise(paise).replace(/[₹,]/g, "");
}
