"use client";

export const read = (data: FormData, key: string) => String(data.get(key) ?? "").trim();

export function Heading({ title, subtitle }: { title: string; subtitle: string }) {
  return <header className="page-heading"><h1>{title}</h1><p>{subtitle}</p></header>;
}
