"use client";

import Link from "next/link";
import { Check, ClipboardCheck, X } from "lucide-react";
import type { Category, Profile } from "./farm-data";
import { categoryNames } from "./farm-data";
import { cropNames, decimalLabel, rupees } from "./crop-estimates";
import type { Comparison } from "./crop-estimates";
import { useLanguage } from "./workspace";

export type ProposedAction =
  | { action: "add_expense"; crop: string; season: string; expense: {
    category: Category; amount_rupees: string; description: string; spent_on: string;
  } }
  | { action: "update_farm"; previous: Profile | null; updated: Profile };
export type Preview = { id: string; proposal: ProposedAction };
export type Decision = "confirm" | "cancel";
export type ActionState = "pending" | "confirmed" | "cancelled";

export type AssistantPayload = {
  kind: "reply" | "advice" | "clarify" | "proposal" | "comparison" | "confirmed" | "cancelled";
  reply: string;
  transcript: string | null;
  action: Preview | null;
  comparison: Comparison | null;
  next_page: "/expenses" | "/profile" | "/profitability" | null;
  audio_base64: string | null;
  audio_content_type: "audio/wav";
  audio_unavailable: boolean;
  sources?: { id: string; title: string; institution: string; url: string }[];
};

export function ActionCard({ preview, state, busy, onDecision }: {
  preview: Preview; state: ActionState; busy: boolean; onDecision: (decision: Decision) => void;
}) {
  const { t } = useLanguage();
  const action = preview.proposal;
  const isExpense = action.action === "add_expense";
  const profileFields = [
    ["name", t("Farmer name", "రైతు పేరు")],
    ["district", t("District", "జిల్లా")],
    ["area_acres", t("Area (acres)", "విస్తీర్ణం (ఎకరాలు)")],
    ["soil_type", t("Soil type", "నేల రకం")],
    ["irrigation_type", t("Irrigation type", "నీటిపారుదల")],
    ["crops", t("Crops", "పంటలు")],
  ] as const;
  const display = (value: string | string[] | undefined) => Array.isArray(value) ? value.join(", ") : (value ?? "");
  const details = isExpense ? [
    { label: t("Crop", "పంట"), value: action.crop },
    { label: t("Crop season", "పంట సీజన్"), value: action.season },
    { label: t("Category", "వర్గం"), value: t(...categoryNames[action.expense.category]) },
    { label: t("Amount", "మొత్తం"), value: rupees(action.expense.amount_rupees) },
    { label: t("Description", "వివరణ"), value: action.expense.description },
    { label: t("Date", "తేదీ"), value: action.expense.spent_on },
  ] : profileFields.flatMap(([key, label]) => {
    const previous = display(action.previous?.[key]);
    const value = display(action.updated[key]);
    return previous === value ? [] : [{ label, value: previous ? `${previous} → ${value}` : value }];
  });
  return <section className="action-preview" aria-label={t("Proposed farm action", "ప్రతిపాదించిన పని")}>
    <div className="panel-title"><ClipboardCheck size={21} /><h3>{isExpense ? t("Add expense", "ఖర్చు జోడించండి") : t("Update farm details", "పొలం వివరాలు మార్చండి")}</h3></div>
    <dl>{details.map(({ label, value }) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
    {state === "pending" ?
      <div className="farm-controls">
        <button type="button" className="primary" disabled={busy} onClick={() => onDecision("confirm")}><Check size={18} />{t("Confirm and save", "నిర్ధారించి సేవ్ చేయండి")}</button>
        <button type="button" className="secondary" disabled={busy} onClick={() => onDecision("cancel")}><X size={17} />{t("Cancel action", "పనిని రద్దు చేయండి")}</button>
      </div> : <p className="form-notice" role="status">{state === "confirmed" ? t("Confirmed and saved", "నిర్ధారించి సేవ్ చేశాం") : t("Cancelled", "రద్దు చేశాం")}</p>}
  </section>;
}

export function VoiceComparison({ comparison }: { comparison: Comparison }) {
  const { t } = useLanguage();
  return <div className="action-preview">
    <h3>{t("Estimates from your inputs", "మీ వివరాల ఆధారంగా అంచనాలు")}</h3>
    <small>{t("Area per crop", "ప్రతి పంట విస్తీర్ణం")} · {decimalLabel(comparison.area_acres)} {t("acres", "ఎకరాలు")}</small>
    <dl>{comparison.crops.map((crop) => <div key={crop.crop}>
      <dt>{t(...cropNames[crop.crop])}</dt><dd>{rupees(crop.profit_rupees)}</dd>
    </div>)}</dl>
    <small>{t("Estimated profit or loss. Uses the prices you supplied.", "అంచనా లాభనష్టాలు. మీరు ఇచ్చిన ధరల ఆధారంగా.")}</small>
  </div>;
}

export function NextFarmPage({ href }: { href: NonNullable<AssistantPayload["next_page"]> }) {
  const { t } = useLanguage();
  const title = {
    "/profile": t("Open farm profile", "పొలం వివరాలు తెరవండి"),
    "/expenses": t("Open farm expenses", "ఖర్చుల పేజీ తెరవండి"),
    "/profitability": t("Open crop comparison", "పంటల పోలిక తెరవండి"),
  };
  return <Link className="secondary inline-flex items-center mt-2" href={href}>{title[href]}</Link>;
}
