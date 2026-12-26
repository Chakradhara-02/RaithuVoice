"use client";

import Link from "next/link";
import { ArrowRight, ChartNoAxesCombined, History, Mic, Plus, ReceiptIndianRupee, Sprout, Wallet } from "lucide-react";
import { useLanguage, useStored } from "./workspace";
import { comparisonKey, rupees } from "./crop-estimates";
import type { SavedComparison } from "./crop-estimates";
import { formatPaise, useFarmData } from "./farm-data";
import { useStatement } from "./finance-pages";

export function Dashboard() {
  const { t, locale } = useLanguage();
  const { data, error, refresh } = useFarmData();
  const statement = useStatement();
  const profile = data?.profile;
  const [comparison] = useStored<SavedComparison | null>(comparisonKey, null);
  const profit = comparison?.result.highest_profit_rupees ?? null;
  const recent = data?.expenses.slice(0, 3) ?? [];

  return <>
    <div className="dashboard-greeting">
      <div><h1>{t("Namaste", "నమస్కారం")}{profile?.name ? `, ${profile.name}` : t(", farmer", ", రైతన్నా")}.</h1>
      <p>{t("Here’s what’s happening on your farm.", "మీ పొలం వివరాలు ఒకేచోట చూడండి.")}</p></div>
      <div className="date-chip"><Sprout size={17} />{new Intl.DateTimeFormat(locale === "te" ? "te-IN" : "en-IN", { dateStyle: "medium", timeZone: "Asia/Kolkata" }).format(new Date())}</div>
    </div>
    <section className="farm-hero" aria-labelledby="hero-title">
      <div className="hero-content">
        <div className="hero-tag"><Mic size={15} />{t("TELUGU VOICE ASSISTANT", "తెలుగు వాయిస్ సహాయకుడు")}</div>
        <h2 id="hero-title">{t("What’s on your mind?", "మీ ప్రశ్న ఏమిటి?")}</h2>
        <p>{t("Ask about crops, record an expense, or check your totals. Speak in Telugu or English.", "పంటల గురించి అడగండి, ఖర్చు నమోదు చేయండి లేదా లెక్కలు చూడండి. తెలుగులో లేదా ఇంగ్లీషులో మాట్లాడండి.")}</p>
        <Link className="hero-button" href="/voice"><Mic size={22} />{t("Ask RaithuVoice", "రైతువాయిస్‌ని అడగండి")}<ArrowRight size={18} /></Link>
      </div>
    </section>
    <div className="section-heading"><h2>{t("Farm overview", "పొలం లెక్కలు")}</h2></div>
    {error && <p className="farm-error" role="alert">{t("Farm records could not load.", "పొలం వివరాలు లోడ్ కాలేదు.")} <button type="button" onClick={() => void refresh()}>{t("Retry", "మళ్లీ ప్రయత్నించండి")}</button></p>}
    <section className="metric-grid" aria-label={t("Farm overview", "పొలం లెక్కలు")}>
      <Link className="card stat" href="/expenses"><span className="tile-icon earth"><Wallet size={21} /></span><div><span>{t("Total expenses", "మొత్తం ఖర్చులు")}</span><strong>{data ? formatPaise(data.summary.total_paise) : "—"}</strong><small>{t("All recorded expenses", "నమోదు చేసిన ఖర్చులు")}</small></div><ArrowRight className="stat-arrow" size={18} /></Link>
      <Link className="card stat" href="/income"><span className="tile-icon sage"><ReceiptIndianRupee size={21} /></span><div><span>{t("Income received", "అందిన ఆదాయం")}</span><strong>{statement.data ? formatPaise(statement.data.totals.income_paise) : "—"}</strong><small>{statement.error ? t("Totals unavailable", "మొత్తాలు అందుబాటులో లేవు") : t("Actual payments received", "అందిన చెల్లింపులు")}</small></div><ArrowRight className="stat-arrow" size={18} /></Link>
      <Link className="card stat" href="/profitability"><span className="tile-icon sage"><ChartNoAxesCombined size={21} /></span><div><span>{t("Estimated profit or loss", "అంచనా లాభం లేదా నష్టం")}</span><strong>{profit === null ? "—" : rupees(profit)}</strong><small>{profit === null ? t("Add a crop estimate", "పంట అంచనాను జోడించండి") : t("Highest result from your last comparison", "చివరి పోలికలో అత్యధిక అంచనా")}</small></div><ArrowRight className="stat-arrow" size={18} /></Link>
    </section>
    <div className="dashboard-bottom">
      <section><div className="section-heading"><h2>{t("Quick actions", "త్వరిత చర్యలు")}</h2></div>
        <div className="card action-list">
          <Link href="/expenses"><span className="tile-icon earth"><Plus size={18} /></span><strong>{t("Add an expense", "ఖర్చు జోడించండి")}</strong><ArrowRight size={17} /></Link>
          <Link href="/income"><span className="tile-icon sand"><ReceiptIndianRupee size={18} /></span><strong>{t("Record a sale", "అమ్మకం నమోదు చేయండి")}</strong><ArrowRight size={17} /></Link>
          <Link href="/profitability"><span className="tile-icon sage"><ChartNoAxesCombined size={18} /></span><strong>{t("Compare crops", "పంటలను పోల్చండి")}</strong><ArrowRight size={17} /></Link>
          <Link href="/profile"><span className="tile-icon sand"><Sprout size={18} /></span><strong>{t("Update farm profile", "పొలం వివరాలు మార్చండి")}</strong><ArrowRight size={17} /></Link>
        </div>
      </section>
      <section><div className="section-heading"><h2>{t("Recent activity", "ఇటీవలి కార్యకలాపాలు")}</h2><Link href="/expenses">{t("View expenses", "ఖర్చులు చూడండి")} <ArrowRight size={15} /></Link></div>
        <div className="card action-list">
          {recent.length ? recent.map((entry) => <div key={entry.id}><span className="tile-icon earth"><Wallet size={18} /></span><div className="grow min-w-0"><strong className="break-words">{entry.description}</strong><small>{entry.spent_on} · {entry.crop}</small></div><b>{formatPaise(entry.amount_paise)}</b></div>) :
            <div className="activity-empty"><span className="tile-icon sand"><History size={20} /></span><div><strong>{error ? t("Records unavailable", "వివరాలు అందుబాటులో లేవు") : data ? t("No activity yet", "కార్యకలాపాలు ఇంకా లేవు") : t("Loading records…", "వివరాలు లోడ్ అవుతున్నాయి…")}</strong>{data && <small>{t("New expenses will appear here.", "కొత్త ఖర్చులు ఇక్కడ కనిపిస్తాయి.")}</small>}</div></div>}
        </div>
      </section>
    </div>
  </>;
}
