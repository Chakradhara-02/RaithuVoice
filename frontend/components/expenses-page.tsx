"use client";

import { bilingualExpense, categoryTitle, displays, expenseNotebook, expenseTitle, periods, todayInIndia } from "../../shared/expense-notebook";
import type { Display, Period } from "../../shared/expense-notebook";
import { rupeePattern } from "../../shared/farm";

import Link from "next/link";
import { useRef, useState } from "react";
import type { FormEvent } from "react";
import { Pencil, Plus, Save, Sprout, Trash2, Wallet } from "lucide-react";
import { Heading, read } from "./farm-pages";
import { categories, categoryNames, formatPaise, rupeeInput, useFarmData } from "./farm-data";
import type { Category, Expense, Season } from "./farm-data";
import { useLanguage, useStored } from "./workspace";

type LegacyExpense = { id: string; title: string; amount: number; date: string };
const emptyLegacy: LegacyExpense[] = [];

export function Expenses() {
  const { t, locale } = useLanguage();
  const { data, error, refresh, mutate } = useFarmData();
  const retry = useRef<{ payload: string; id: string } | null>(null);
  const [legacy, setLegacy] = useStored("rv-expenses", emptyLegacy);
  const [importing, setImporting] = useState<LegacyExpense>();
  const [expense, setExpense] = useState<Expense>();
  const [season, setSeason] = useState<Season>();
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [failure, setFailure] = useState("");
  const [mode, setMode] = useStored<Display | null>("rv-expense-display", null);
  const [query, setQuery] = useState("");
  const [filterCategory, setFilterCategory] = useState("");
  const [filterSeason, setFilterSeason] = useState("");
  const [filterCrop, setFilterCrop] = useState("");
  const [period, setPeriod] = useState<Period>("week");
  const display = mode ?? (locale === 'en' ? 'en' : 'te');
  const notebook = expenseNotebook(data?.expenses ?? [], query, filterCategory, filterSeason, filterCrop, period);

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
    const te = read(fields, "description_te");
    const en = read(fields, "description_en");
    if (!te && !en) {
      setFailure(t("Enter a description in at least one language.", "కనీసం ఒక భాషలో వివరణ నమోదు చేయండి."));
      return;
    }
    if (expense && !window.confirm(t("Save changes to this expense?", "ఈ ఖర్చు మార్పులు సేవ్ చేయాలా?"))) return;
    const input = bilingualExpense({
        description: display === "en" ? en || te : te || en, description_te: te, description_en: en,
        category: read(fields, "category") as Category,
        amount_rupees: read(fields, "amount"), spent_on: read(fields, "date"),
        season_id: Number(read(fields, "season_id")),
    });
    const payload = JSON.stringify(input);
    if (!expense && retry.current?.payload !== payload) retry.current = { payload, id: crypto.randomUUID() };
    void perform(async () => {
      await mutate(expense ? `expenses/${expense.id}` : "expenses", expense ? "PUT" : "POST",
        input, expense ? undefined : retry.current?.id);
      if (!expense) retry.current = null;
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
    <Heading title={t("Digital expense notebook", "డిజిటల్ ఖర్చుల పుస్తకం")} subtitle={t("Track your spending by crop, category and season.", "పంట, వర్గం, సీజన్ వారీగా మీ ఖర్చులను చూడండి.")} />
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
              <label>{t("Description", "వివరణ")} · తెలుగు<input lang="te" name="description_te" maxLength={80}
                defaultValue={expense?.description_te || (importing && /[ఀ-౿]/.test(importing.title) ? importing.title : "")} /></label>
              <label>{t("Description", "వివరణ")} · English<input lang="en" name="description_en" maxLength={80}
                defaultValue={expense?.description_en || (importing && !/[ఀ-౿]/.test(importing.title) ? importing.title : "")} /></label>
              <div className="farm-grid">
                <div className="select-field"><label htmlFor="expense-category">{t("Category", "వర్గం")}</label><select id="expense-category" name="category" required defaultValue={expense?.category ?? ""}><option value="" disabled>{t("Choose a category", "వర్గం ఎంచుకోండి")}</option>{categories.map((item) => <option key={item} value={item}>{t(...categoryNames[item])}</option>)}</select></div>
                <div className="select-field"><label htmlFor="expense-season">{t("Crop season", "పంట సీజన్")}</label><select id="expense-season" name="season_id" required defaultValue={expense?.season_id ?? ""}><option value="" disabled>{t("Choose a season", "సీజన్ ఎంచుకోండి")}</option>{data.seasons.map((item) => <option key={item.id} value={item.id}>{item.name} · {item.crop}</option>)}</select></div>
                <label>{t("Amount (₹)", "మొత్తం (₹)")}<input name="amount" type="text" inputMode="decimal" pattern={rupeePattern} maxLength={12} defaultValue={expense ? rupeeInput(expense.amount_paise) : importing?.amount.toFixed(2)} required /></label>
                <label>{t("Date", "తేదీ")}<input name="date" type="date" defaultValue={expense?.spent_on ?? importing?.date ?? todayInIndia()} required /></label>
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
        <Link className="primary inline-flex mb-4" href="/voice">{t("Add expenses by voice", "మాట్లాడి ఖర్చులు జోడించండి")}</Link>
        <div className="field-grid farm-grid">
          <label>{t("Search expenses", "ఖర్చులు వెతకండి")}<input type="search" value={query} onChange={(event) => setQuery(event.target.value)} /></label>
          <label>{t("Display language", "ప్రదర్శన భాష")}<select value={display} onChange={(event) => setMode(event.target.value as Display)}>
            {displays.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select></label>
          <label>{t("Category", "వర్గం")}<select value={filterCategory} onChange={(event) => setFilterCategory(event.target.value)}>
            <option value="">{t("All categories", "అన్ని వర్గాలు")}</option>
            {categories.map((key) => <option key={key} value={key}>{categoryTitle(key, display)}</option>)}
          </select></label>
          <label>{t("Crop", "పంట")}<select value={filterCrop} onChange={(event) => setFilterCrop(event.target.value)}>
            <option value="">{t("All crops", "అన్ని పంటలు")}</option>
            {[...new Set(data.seasons.map((entry) => entry.crop))].map((crop) => <option key={crop}>{crop}</option>)}
          </select></label>
          <label>{t("Crop season", "పంట సీజన్")}<select value={filterSeason} onChange={(event) => setFilterSeason(event.target.value)}>
            <option value="">{t("All seasons", "అన్ని సీజన్లు")}</option>
            {data.seasons.map((entry) => <option key={entry.id} value={entry.id}>{entry.crop} · {entry.name}</option>)}
          </select></label>
          <label>{t("Summary period", "సారాంశ కాలం")}<select value={period} onChange={(event) => setPeriod(event.target.value as Period)}>
            {periods.map(([key, en, te]) => <option key={key} value={key}>{t(en, te)}</option>)}
          </select></label>
        </div>
        <p>{t("Cumulative expenses", "మొత్తం ఖర్చులు")} · <strong>{formatPaise(data.summary.total_paise)}</strong></p>
        <p>{t("Matching expenses", "సరిపోలిన ఖర్చులు")} · <strong>{formatPaise(notebook.total)}</strong></p>
        <div className="farm-grid my-3">
          <div><h3>{period === "week" ? t("Week starting Monday", "సోమవారం మొదలయ్యే వారం") : t("Period totals", "కాలం మొత్తాలు")}</h3>
            <ul className="expense-list">{notebook.periods.map((group) => <li key={group.label}><span className="grow">{group.label}</span><b>{formatPaise(group.total)}</b></li>)}</ul></div>
          <div><h3>{t("Matching category totals", "సరిపోలిన వర్గాల మొత్తాలు")}</h3>
            <ul className="expense-list">{notebook.categories.map((group) => <li key={group.label}><span className="grow">{categoryTitle(group.label, display)}</span><b>{formatPaise(group.total)}</b></li>)}</ul></div>
        </div>
        <h2>{t("Expense history", "ఖర్చుల చరిత్ర")}</h2>
        {!notebook.count && <p className="empty-note">{t("No matching expenses.", "సరిపోలిన ఖర్చులు లేవు.")}</p>}
        {notebook.days.map((group) => <div key={group.label} className="my-3">
          <h3><time dateTime={group.label}>{group.label}</time> · {formatPaise(group.total)}</h3>
        <ul className="expense-list">{group.entries.map((item) => <li key={item.id}>
          <div className="grow min-w-0"><strong className="break-words">{expenseTitle(item, display)}</strong><small>{item.spent_on} · {categoryTitle(item.category, display)} · {item.crop} / {item.season}</small></div>
          <b>{formatPaise(item.amount_paise)}</b>
          {item.receipt_scan_id && <a className="secondary" href={"/api/v1/farm/receipt-scans/" + item.receipt_scan_id + "/attachment"}>{t("Receipt", "రసీదు")}</a>}
          <button className="icon-button edit-button" type="button" disabled={busy} aria-label={`${t("Edit expense", "ఖర్చు మార్చండి")}: ${expenseTitle(item, display)}`} onClick={() => { setImporting(undefined); setExpense(item); document.querySelector("main")?.scrollIntoView({ block: "start" }); }}><Pencil size={17} /></button>
          <button className="icon-button" type="button" disabled={busy} aria-label={`${t("Delete expense", "ఖర్చు తొలగించండి")}: ${expenseTitle(item, display)}`} onClick={() => remove("expenses", item.id)}><Trash2 size={17} /></button>
        </li>)}</ul>
        </div>)}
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
