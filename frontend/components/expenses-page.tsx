"use client";

import Link from "next/link";
import { useState } from "react";
import type { FormEvent } from "react";
import { Pencil, Plus, Save, Sprout, Trash2, Wallet } from "lucide-react";
import { Heading, read } from "./farm-pages";
import { categories, categoryNames, formatPaise, rupeeInput, useFarmData } from "./farm-data";
import type { Category, Expense, Season } from "./farm-data";
import { useLanguage, useStored } from "./workspace";

type LegacyExpense = { id: string; title: string; amount: number; date: string };
const emptyLegacy: LegacyExpense[] = [];

export function Expenses() {
  const { t } = useLanguage();
  const { data, error, refresh, mutate } = useFarmData();
  const [legacy, setLegacy] = useStored("rv-expenses", emptyLegacy);
  const [importing, setImporting] = useState<LegacyExpense>();
  const [expense, setExpense] = useState<Expense>();
  const [season, setSeason] = useState<Season>();
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [failure, setFailure] = useState("");

  async function perform(action: () => Promise<void>, message: string) {
    setBusy(true);
    setNotice("");
    setFailure("");
    try {
      await action();
      setNotice(message);
    } catch (error) {
      setFailure(error instanceof Error ? error.message : t("Could not save changes.", "మార్పులు సేవ్ కాలేదు."));
    } finally {
      setBusy(false);
    }
  }

  function saveExpense(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    void perform(async () => {
      await mutate(expense ? `expenses/${expense.id}` : "expenses", expense ? "PUT" : "POST", {
        description: read(fields, "description"), category: read(fields, "category"),
        amount_rupees: read(fields, "amount"), spent_on: read(fields, "date"),
        season_id: Number(read(fields, "season_id")),
      });
      if (importing) setLegacy(legacy.filter(({ id }) => id !== importing.id));
      form.reset();
      setImporting(undefined);
      setExpense(undefined);
    }, t("Expense saved.", "ఖర్చు సేవ్ అయ్యింది."));
  }

  function saveSeason(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    void perform(async () => {
      await mutate(season ? `seasons/${season.id}` : "seasons", season ? "PUT" : "POST", {
        name: read(fields, "name"), crop: read(fields, "crop"),
      });
      form.reset();
      setSeason(undefined);
    }, t("Crop season saved.", "పంట సీజన్ సేవ్ అయ్యింది."));
  }

  function remove(kind: "expenses" | "seasons", id: number) {
    if (!window.confirm(kind === "expenses" ? t("Delete this expense?", "ఈ ఖర్చును తొలగించాలా?") : t("Delete this crop season?", "ఈ పంట సీజన్‌ను తొలగించాలా?"))) return;
    void perform(async () => {
      await mutate(`${kind}/${id}`, "DELETE");
      if (kind === "expenses" && expense?.id === id) setExpense(undefined);
      if (kind === "seasons" && season?.id === id) setSeason(undefined);
    }, t("Record deleted.", "వివరం తొలగించబడింది."));
  }

  return <>
    <Heading title={t("Farm expenses", "వ్యవసాయ ఖర్చులు")} subtitle={t("Track your spending by crop, category and season.", "పంట, వర్గం, సీజన్ వారీగా మీ ఖర్చులను చూడండి.")} />
    {error && <p className="farm-error" role="alert">{t("Farm records could not load.", "పొలం వివరాలు లోడ్ కాలేదు.")} <button type="button" onClick={() => void refresh()}>{t("Retry", "మళ్లీ ప్రయత్నించండి")}</button></p>}
    {failure && <p className="farm-error" role="alert">{failure}</p>}
    <div className="form-notice" role="status">{notice}</div>
    {!data && !error && <p role="status">{t("Loading expenses…", "ఖర్చులు లోడ్ అవుతున్నాయి…")}</p>}
    {data && !data.profile && <section className="card form-card"><h2>{t("Set up your farm to start", "ముందుగా పొలం వివరాలు నమోదు చేయండి")}</h2><p className="storage-note">{t("Save a farm profile, then add a crop season to record expenses.", "పొలం వివరాలు సేవ్ చేసి, పంట సీజన్ జోడించిన తర్వాత ఖర్చులను నమోదు చేయండి.")}</p><Link className="primary mt-4" href="/profile">{t("Open farm profile", "పొలం వివరాలు తెరవండి")}</Link></section>}
    {data?.profile && <>
      <div className="farm-grid">
        <section className="card form-card">
          <div className="panel-title"><span className="tile-icon sage"><Sprout size={20} /></span><h2>{t("Crop seasons", "పంట సీజన్లు")}</h2></div>
          <form className="field-grid" onSubmit={saveSeason} key={season?.id ?? "new"}>
            <label>{t("Season name", "సీజన్ పేరు")}<input name="name" required maxLength={80} defaultValue={season?.name} placeholder={t("e.g. Kharif 2026", "ఉదా. ఖరీఫ్ 2026")} /></label>
            <label>{t("Crop", "పంట")}<input name="crop" required maxLength={80} defaultValue={season?.crop} list="profile-crops" /><datalist id="profile-crops">{data.profile.crops.map((crop) => <option key={crop} value={crop} />)}</datalist></label>
            <div className="farm-controls"><button className="primary" type="submit" disabled={busy}>{season ? <Save size={17} /> : <Plus size={17} />}{season ? t("Save season", "సీజన్ సేవ్ చేయండి") : t("Add season", "సీజన్ జోడించండి")}</button>{season && <button className="secondary" type="button" onClick={() => setSeason(undefined)}>{t("Cancel", "రద్దు")}</button>}</div>
          </form>
          <ul className="expense-list">{data.seasons.map((item) => <li key={item.id}>
            <div className="grow min-w-0"><strong className="break-words">{item.name}</strong><small>{item.crop}</small></div>
            <button className="icon-button edit-button" type="button" disabled={busy} aria-label={`${t("Edit season", "సీజన్ మార్చండి")}: ${item.name}`} onClick={() => setSeason(item)}><Pencil size={16} /></button>
            <button className="icon-button" type="button" disabled={busy} aria-label={`${t("Delete season", "సీజన్ తొలగించండి")}: ${item.name}`} onClick={() => remove("seasons", item.id)}><Trash2 size={17} /></button>
          </li>)}</ul>
        </section>
        <section className="card form-card">
          <div className="panel-title"><span className="tile-icon earth"><Wallet size={20} /></span><h2>{expense ? t("Edit expense", "ఖర్చు మార్చండి") : t("Add an expense", "ఖర్చు జోడించండి")}</h2></div>
          {data.seasons.length === 0 ? <p className="empty-note">{t("Add a crop season first.", "ముందుగా పంట సీజన్‌ను జోడించండి.")}</p> :
            <form className="field-grid" onSubmit={saveExpense} key={expense?.id ?? importing?.id ?? "new"}>
              <label>{t("Expense name", "ఖర్చు పేరు")}<input name="description" required maxLength={80} defaultValue={expense?.description ?? importing?.title} /></label>
              <div className="farm-grid">
                <div className="select-field"><label htmlFor="expense-category">{t("Category", "వర్గం")}</label><select id="expense-category" name="category" required defaultValue={expense?.category ?? ""}><option value="" disabled>{t("Choose a category", "వర్గం ఎంచుకోండి")}</option>{categories.map((item) => <option key={item} value={item}>{t(...categoryNames[item])}</option>)}</select></div>
                <div className="select-field"><label htmlFor="expense-season">{t("Crop season", "పంట సీజన్")}</label><select id="expense-season" name="season_id" required defaultValue={expense?.season_id ?? ""}><option value="" disabled>{t("Choose a season", "సీజన్ ఎంచుకోండి")}</option>{data.seasons.map((item) => <option key={item.id} value={item.id}>{item.name} · {item.crop}</option>)}</select></div>
                <label>{t("Amount (₹)", "మొత్తం (₹)")}<input name="amount" type="text" inputMode="decimal" pattern="[0-9]{1,9}(\.[0-9]{1,2})?" maxLength={12} defaultValue={expense ? rupeeInput(expense.amount_paise) : importing?.amount.toFixed(2)} required /></label>
                <label>{t("Date", "తేదీ")}<input name="date" type="date" defaultValue={expense?.spent_on ?? importing?.date} required /></label>
              </div>
              <div className="farm-controls"><button className="primary" type="submit" disabled={busy}>{expense ? <Save size={18} /> : <Plus size={18} />}{expense ? t("Save expense", "ఖర్చు సేవ్ చేయండి") : t("Add expense", "ఖర్చు జోడించండి")}</button>{(expense || importing) && <button className="secondary" type="button" onClick={() => { setExpense(undefined); setImporting(undefined); }}>{t("Cancel", "రద్దు")}</button>}</div>
            </form>}
          {legacy.length > 0 && <details className="legacy-records"><summary>{t("Expenses from this browser’s old tracker", "ఈ బ్రౌజర్‌లోని పాత ఖర్చులు")}</summary>
            <p className="storage-note">{t("Review each record and assign it a crop season and category before saving.", "ప్రతి ఖర్చును పరిశీలించి సీజన్, వర్గం ఎంచుకున్న తర్వాత సేవ్ చేయండి.")}</p>
            <ul className="expense-list">{legacy.map((item) => <li key={item.id}><span className="grow">{item.title}</span><button className="secondary" type="button" disabled={busy || !data.seasons.length} onClick={() => { setExpense(undefined); setImporting(item); }}>{t("Use in form", "ఫారమ్‌లో వాడండి")}</button></li>)}</ul>
          </details>}
        </section>
      </div>
      <section className="card form-card mt-4">
        <div className="panel-title"><span className="tile-icon earth"><Wallet size={20} /></span><div><h2>{t("Expense history", "ఖర్చుల చరిత్ర")}</h2><p>{t("Total", "మొత్తం")} · <strong>{formatPaise(data.summary.total_paise)}</strong></p></div></div>
        {!data.expenses.length && <p className="empty-note">{t("Your saved expenses will appear here.", "సేవ్ చేసిన ఖర్చులు ఇక్కడ కనిపిస్తాయి.")}</p>}
        <ul className="expense-list">{data.expenses.map((item) => <li key={item.id}>
          <div className="grow min-w-0"><strong className="break-words">{item.description}</strong><small>{item.spent_on} · {t(...categoryNames[item.category])} · {item.crop} / {item.season}</small></div>
          <b>{formatPaise(item.amount_paise)}</b>
          <button className="icon-button edit-button" type="button" disabled={busy} aria-label={`${t("Edit expense", "ఖర్చు మార్చండి")}: ${item.description}`} onClick={() => { setImporting(undefined); setExpense(item); document.querySelector("main")?.scrollIntoView({ block: "start" }); }}><Pencil size={17} /></button>
          <button className="icon-button" type="button" disabled={busy} aria-label={`${t("Delete expense", "ఖర్చు తొలగించండి")}: ${item.description}`} onClick={() => remove("expenses", item.id)}><Trash2 size={17} /></button>
        </li>)}</ul>
      </section>
      <div className="cost-breakdowns mt-4">
        {[
          { heading: t("By crop", "పంట వారీగా"), entries: data.summary.by_crop.map((item) => ({ ...item, key: item.label })) },
          { heading: t("By category", "వర్గం వారీగా"), entries: data.summary.by_category.map((item) => ({ ...item, key: item.label, label: t(...categoryNames[item.label as Category]) })) },
          { heading: t("By season", "సీజన్ వారీగా"), entries: data.summary.by_season.map((item) => ({ ...item, key: item.season_id, label: `${item.label} · ${item.crop}` })) },
        ].map(({ heading, entries }) => <section className="card form-card" key={heading}>
          <h2>{heading}</h2>
          {entries.length ? <ul className="expense-list">{entries.map((entry) => <li key={entry.key}><span className="grow break-words">{entry.label}</span><b>{formatPaise(entry.amount_paise)}</b></li>)}</ul> : <p className="empty-note">{t("No expenses yet.", "ఇంకా ఖర్చులు లేవు.")}</p>}
        </section>)}
      </div>
    </>}
  </>;
}
