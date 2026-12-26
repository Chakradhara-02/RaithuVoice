"use client";

import { useCallback, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { FolderOpen, LoaderCircle } from "lucide-react";
import { webApi } from "../../shared/api";
import { openSession } from "./farm-data";
import { useLanguage } from "./workspace";

export function useRecords<T>(path: string, enabled = true) {
  const [state, setState] = useState<{ path: string; data?: T; error?: string }>({ path });
  const [revision, setRevision] = useState(0);
  const reload = useCallback(() => setRevision((n) => n + 1), []);
  useEffect(() => {
    if (!enabled) return;
    let active = true;
    void openSession().then(() => webApi.request<T>(path)).then(
      (data) => { if (active) setState({ path, data }); },
      (error: unknown) => { if (active) setState({ path, error: error instanceof Error ? error.message : "Request failed." }); },
    );
    return () => { active = false; };
  }, [path, enabled, revision]);
  return { ...(state.path === path ? state : { path }), reload };
}

export function LoadState({ error, retry, loading, empty }: {
  error?: string; retry?: () => void; loading?: boolean; empty?: string;
}) {
  const { t } = useLanguage();
  if (error) return <div className="panel-message" role="alert"><div><strong>{t("Couldn’t load records", "వివరాలు లోడ్ కాలేదు")}</strong><p>{error}</p></div>
    {retry && <button type="button" className="secondary" onClick={retry}>{t("Retry", "మళ్లీ ప్రయత్నించండి")}</button>}</div>;
  if (loading) return <div className="panel-message" role="status"><LoaderCircle size={20} className="animate-spin" />{t("Loading records…", "వివరాలు లోడ్ అవుతున్నాయి…")}</div>;
  if (empty) return <div className="panel-message"><FolderOpen size={22} /><p>{empty}</p></div>;
  return null;
}

export function DataTable({ title, columns, rows }: { title: string; columns: string[]; rows: ReactNode[][] }) {
  return <div className="data-table-scroll" tabIndex={0} role="region" aria-label={title}>
    <table className="data-table"><caption className="sr-only">{title}</caption>
      <thead><tr>{columns.map((label, index) => <th key={index} scope="col">{label}</th>)}</tr></thead>
      <tbody>{rows.map((cells, index) => <tr key={index}>{cells.map((cell, i) => <td key={i}>{cell}</td>)}</tr>)}</tbody>
    </table>
  </div>;
}

export const localDate = () => new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());

export function fixedPoint(value: string, places: number): number {
  if (!new RegExp(`^[0-9]{1,12}(\\.[0-9]{1,${places}})?$`).test(value)) throw new Error("Enter a valid decimal amount.");
  const [whole, fraction = ""] = value.split(".");
  const result = Number(whole + fraction.padEnd(places, "0"));
  if (!Number.isSafeInteger(result)) throw new Error("The value is too large.");
  return result;
}
