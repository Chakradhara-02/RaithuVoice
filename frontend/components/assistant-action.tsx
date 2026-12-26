"use client";

import Link from "next/link";
import { Check, ClipboardCheck, X } from "lucide-react";
import { useState } from "react";
import { categories, categoryNames, formatPaise, rupeePattern } from "../../shared/farm";
import type { Category, ExpenseInput } from "../../shared/farm";
import { bilingualExpense, exactPaise } from "../../shared/expense-notebook";
import { draftExpenses, proposalDetails } from "../../shared/assistant";
import type { ActionState, AssistantAnswer, Decision, Preview } from "../../shared/assistant";
import { useFarmData } from "./farm-data";
import { cropNames, decimalLabel, rupees } from "./crop-estimates";
import type { Comparison } from "./crop-estimates";
import { useLanguage } from "./workspace";

export type { ActionState, Decision } from "../../shared/assistant";
export type AssistantPayload = AssistantAnswer & { comparison: Comparison | null };

export function ActionCard({ preview, state, busy, onDecision }: {
  preview: Preview; state: ActionState; busy: boolean;
  onDecision: (decision: Decision, expenses?: ExpenseInput[]) => void;
}) {
  const { t } = useLanguage();
  const { data } = useFarmData();
  const [items, setItems] = useState(() => draftExpenses(preview.proposal));
  const isExpense = items.length > 0;
  const details = proposalDetails(preview.proposal, t);
  const total = items.reduce((sum, item) => sum + exactPaise(item.amount_rupees), 0);

  function change(index: number, change: Partial<ExpenseInput>) {
    setItems((current) => current.map((item, position) => position === index ? { ...item, ...change } : item));
  }

  return <section className="action-preview" aria-label={t("Proposed farm action", "ప్రతిపాదించిన పని")}>
    <div className="panel-title"><ClipboardCheck size={21} /><h3>{isExpense
      ? t("Review expenses", "ఖర్చులను పరిశీలించండి") : t("Review farm action", "పొలం పనిని పరిశీలించండి")}</h3></div>
    {details.length > 0 && <dl>{details.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>}
    <form onSubmit={(event) => {
      event.preventDefault();
      onDecision("confirm", isExpense ? items.map(bilingualExpense) : undefined);
    }}>
      {isExpense && <>
        {items.map((item, index) => <fieldset className="field-grid my-3" key={index} disabled={busy || state !== "pending"}>
          <legend>{t("Expense", "ఖర్చు")} {index + 1}</legend>
          <label>{t("Crop season", "పంట సీజన్")}<select value={item.season_id} onChange={(event) => change(index, { season_id: Number(event.target.value) })} required>
            {(data?.seasons ?? []).map((season) => <option key={season.id} value={season.id}>{season.crop} · {season.name}</option>)}
          </select></label>
          <label>{t("Category", "వర్గం")}<select value={item.category} onChange={(event) => change(index, { category: event.target.value as Category })}>
            {categories.map((category) => <option key={category} value={category}>{t(...categoryNames[category])}</option>)}
          </select></label>
          <div className="farm-grid">
            <label>{t("Amount (₹)", "మొత్తం (₹)")}<input inputMode="decimal" pattern={rupeePattern} value={item.amount_rupees} onChange={(event) => change(index, { amount_rupees: event.target.value })} required /></label>
            <label>{t("Date", "తేదీ")}<input type="date" value={item.spent_on} onChange={(event) => change(index, { spent_on: event.target.value })} required /></label>
          </div>
          <label>తెలుగు<input lang="te" maxLength={80} value={item.description_te ?? ""} onChange={(event) => change(index, { description_te: event.target.value, description: event.target.value || item.description_en || item.description })} /></label>
          <label>English<input lang="en" maxLength={80} value={item.description_en ?? ""} onChange={(event) => change(index, { description_en: event.target.value, description: event.target.value || item.description_te || item.description })} /></label>
        </fieldset>)}
        <p><strong>{t("Total", "మొత్తం")} · {formatPaise(total)}</strong></p>
      </>}
      {state === "pending" ? <div className="farm-controls mt-3">
        <button type="submit" className="primary" disabled={busy || (isExpense && (!data?.seasons.length || items.some((item) => !exactPaise(item.amount_rupees))))}><Check size={18} />{t("Confirm and save", "నిర్ధారించి సేవ్ చేయండి")}</button>
        <button type="button" className="secondary" disabled={busy} onClick={() => onDecision("cancel")}><X size={17} />{t("Cancel action", "పనిని రద్దు చేయండి")}</button>
      </div> : <p role="status">{state === "confirmed" ? t("Confirmed and saved", "నిర్ధారించి సేవ్ చేశాం") : t("Cancelled", "రద్దు చేశాం")}</p>}
    </form>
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
    "/budget": t("Open budgets", "బడ్జెట్ తెరవండి"),
    "/reports": t("Open reports", "నివేదికలు తెరవండి"),
    "/income": t("Open income", "ఆదాయం తెరవండి"),
    "/inventory": t("Open inventory", "నిల్వలు తెరవండి"),
    "/profitability": t("Open profit and loss", "లాభనష్టాలు తెరవండి"),
  };
  return <Link className="secondary inline-flex items-center mt-2" href={href}>{title[href]}</Link>;
}
