"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { jsonRequest, webApi } from "../../shared/api";
import { blankItem, headerFields, itemFields, receiptBody, receiptMath, scanPath, watchScan } from "../../shared/bookkeeping";
import type { BudgetReport, BudgetRow, Draft, Scan, ScanItem, ScanList } from "../../shared/bookkeeping";
import type { AssistantAnswer } from "../../shared/assistant";
import { categories, categoryNames, formatPaise } from "../../shared/farm";
import { openSession, useFarmData } from "./farm-data";
import { Heading } from "./farm-pages";
import { DataTable, fixedPoint, LoadState, useRecords } from "./records-ui";
import { useLanguage } from "./workspace";

export function BudgetPage() {
  const { t, locale } = useLanguage();
  const { data } = useFarmData();
  const [chosen, setChosen] = useState<number>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const [answer, setAnswer] = useState<AssistantAnswer>();
  const season = chosen ?? data?.seasons[0]?.id;
  const path = "/farm/seasons/" + season + "/budget";
  const report = useRecords<BudgetReport>(path, !!season);
  const analytics = report.data;
  const maximum = Math.max(1, ...analytics?.months.map((row) => row.amount_paise) ?? []);
  const label = (row: BudgetRow) => row.category ? t(...categoryNames[row.category]) : t("Total cultivation budget", "మొత్తం సాగు బడ్జెట్");
  async function perform(task: () => Promise<void>) {
    setBusy(true); setError(""); setSaved(false);
    try { await task(); }
    catch (failure) { setError((failure as Error).message); }
    finally { setBusy(false); }
  }

  return <>
    <Heading title={t("Budget and expense analytics", "బడ్జెట్, ఖర్చుల విశ్లేషణ")} subtitle={t("Plan spending by season and compare it with your recorded expenses.", "సీజన్ బడ్జెట్‌ను నమోదైన ఖర్చులతో పోల్చండి.")} />
    <Link className="secondary inline-flex mb-3" href="/voice">{t("Set a budget by voice", "మాట్లాడి బడ్జెట్ పెట్టండి")}</Link>
    {!season && <p>{t("Add a crop season to set a budget.", "బడ్జెట్ కోసం పంట సీజన్ జోడించండి.")}</p>}
    {!!season && <section className="card form-card">
      <label>{t("Crop season", "పంట సీజన్")} <select value={season} disabled={busy} onChange={(e) => { setChosen(Number(e.target.value)); setAnswer(undefined); setSaved(false); }}>
        {data?.seasons.map((row) => <option key={row.id} value={row.id}>{row.crop} · {row.name}</option>)}
      </select></label>
      <form className="field-grid my-3" key={season} onSubmit={(event) => {
        event.preventDefault();
        const fields = new FormData(event.currentTarget);
        void perform(async () => {
          await webApi.request(path, jsonRequest("PUT", { category: fields.get("category") || null, amount_paise: fixedPoint(String(fields.get("amount")), 2) }));
          report.reload(); setAnswer(undefined); setSaved(true);
        });
      }}>
        <label>{t("Budget category", "బడ్జెట్ వర్గం")}<select name="category">
          <option value="">{t("Total cultivation budget", "మొత్తం సాగు బడ్జెట్")}</option>
          {categories.map((key) => <option key={key} value={key}>{t(...categoryNames[key])}</option>)}
        </select></label>
        <label>{t("Planned amount (₹)", "బడ్జెట్ మొత్తం (₹)")}<input name="amount" inputMode="decimal" required /></label>
        <button className="primary" disabled={busy}>{t("Save budget limit", "బడ్జెట్ సేవ్ చేయండి")}</button>
      </form>
      {saved && <p role="status">{t("Budget saved.", "బడ్జెట్ సేవ్ అయ్యింది.")}</p>}
      <LoadState error={report.error} retry={report.reload} loading={!analytics} />
    </section>}
    {analytics && <section className="card form-card my-4">
      <h2>{t("Planned and recorded spending", "బడ్జెట్, నమోదైన ఖర్చులు")}</h2>
      {[analytics.total, ...analytics.categories].map((row) => <div key={row.category ?? "total"} className="my-3">
        <strong>{label(row)}</strong>
        <div>{t("Spent", "ఖర్చు")} {formatPaise(row.spent_paise)} · {t("Planned", "బడ్జెట్")} {row.planned_paise === null ? "—" : formatPaise(row.planned_paise)}</div>
        {row.planned_paise !== null && <progress className="w-full" aria-label={label(row)} max={Math.max(1, row.planned_paise)}
          value={Math.min(Math.max(1, row.planned_paise), row.spent_paise)} />}
        {row.remaining_paise !== null && <p className={row.overspent_paise ? "loss-number" : undefined}>
          {row.overspent_paise ? t("Over budget", "బడ్జెట్ దాటింది") : t("Remaining", "మిగిలింది")} · {formatPaise(Math.abs(row.remaining_paise))}
        </p>}
      </div>)}
      <p>{t("Cost per acre", "ఎకరాకు ఖర్చు")} · {analytics.cost_per_acre_rupees === null ? "—" : "₹" + analytics.cost_per_acre_rupees}</p>
      {analytics.previous && <p>{t("Previous completed season", "గత పూర్తయిన సీజన్")} · {analytics.previous.season} · {formatPaise(analytics.previous.spent_paise)}
        {" · "}{t("Difference", "తేడా")} {formatPaise(analytics.previous.difference_paise)}</p>}
      {!!analytics.unusual.length && <section><h3>{t("Spending to review", "పరిశీలించాల్సిన ఖర్చు")}</h3>
        {analytics.unusual.map((row) => <p key={row.category}>{t(...categoryNames[row.category])} · {formatPaise(row.spent_paise)} ·
          {" "}{t("Previous monthly median", "గత నెలల మధ్య విలువ")} {formatPaise(row.baseline_paise)}</p>)}
      </section>}
      <h3>{t("Monthly expense trend", "నెలవారీ ఖర్చు ధోరణి")}</h3>
      {analytics.months.length === 0 && <p>{t("No expenses in this season.", "ఈ సీజన్‌కు ఖర్చులు లేవు.")}</p>}
      {!!analytics.months.length && <DataTable title={t("Monthly recorded expenses", "నెలవారీ నమోదైన ఖర్చులు")}
        columns={[t("Month", "నెల"), t("Spent", "ఖర్చు"), t("Trend", "ధోరణి")]}
        rows={analytics.months.map((row) => [row.month, formatPaise(row.amount_paise),
          <progress key={row.month} aria-hidden="true" max={maximum} value={row.amount_paise} />])} />}
      <p>{t("Categories are ordered by highest recorded spending. Alerts flag changes to review. Essential inputs depend on crop conditions.",
        "వర్గాలు ఎక్కువ ఖర్చు నుంచి చూపుతాం. హెచ్చరికలు పరిశీలించాల్సిన మార్పులు. అవసరమైన ఇన్‌పుట్లు పంట పరిస్థితిపై ఆధారపడతాయి.")}</p>
      <button className="secondary mt-3" disabled={busy} onClick={() => void perform(async () => {
        setAnswer(await webApi.request<AssistantAnswer>(path + "/summary?language=" + (locale === "en" ? "en-IN" : "te-IN"),
          { method: "POST" }, undefined, 60000));
      })}>{busy ? t("Working…", "సిద్ధం చేస్తున్నాం…") : t("Explain and speak summary", "బడ్జెట్ వివరించి వినిపించండి")}</button>
      {answer && <div role="status"><p>{answer.reply}</p>
        {answer.audio_base64 && <audio controls aria-label={t("Play budget summary", "బడ్జెట్ సారాంశం వినండి")} src={"data:audio/wav;base64," + answer.audio_base64} />}
      </div>}
    </section>}
    {error && <p role="alert" className="farm-error">{error}</p>}
  </>;
}

export function ReceiptsPage() {
  const { t } = useLanguage();
  const { data, refresh } = useFarmData();
  const list = useRecords<ScanList>(scanPath);
  const [id, setId] = useState("");
  const [scan, setScan] = useState<Scan>();
  const [draft, setDraft] = useState<Draft>();
  const [season, setSeason] = useState<number>();
  const [included, setIncluded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [language, setLanguage] = useState("te-IN");

  useEffect(() => {
    if (!id) return;
    const controller = new AbortController();
    void watchScan(webApi, id, controller.signal).then((result) => {
      if (!result) return;
      setScan(result);
      if (result.state === "review") setDraft(result.draft);
    }).catch((failure: Error) => { if (!controller.signal.aborted) setError(failure.message); });
    return () => controller.abort();
  }, [id, attempt]);

  function open(nextId: string) {
    setError(""); setDraft(undefined); setIncluded(false); setScan({ state: "scanning" }); setId(nextId); setAttempt((n) => n + 1);
  }

  async function perform(task: () => Promise<void>) {
    setBusy(true); setError("");
    try { await task(); }
    catch (failure) { setError((failure as Error).message); }
    finally { setBusy(false); }
  }

  const math = draft && receiptMath(draft, included);
  const uncertain = scan?.state === "review" ? scan.uncertain : [];
  const mark = (key: string) => uncertain.includes(key);
  const review = t("Check this field", "ఈ వివరాన్ని తనిఖీ చేయండి");

  function changeItem(index: number, patch: Partial<ScanItem>) {
    setDraft((current) => current && ({ ...current, items: current.items.map((row, i) => i === index ? { ...row, ...patch } : row) }));
  }

  return <>
    <Heading title={t("Scan farm receipts", "పొలం రసీదులు స్కాన్ చేయండి")} subtitle={t("Upload one bill, inspect the extracted details, and confirm the expenses.", "ఒక బిల్లు అప్‌లోడ్ చేసి వివరాలను చూసి ఖర్చులు నిర్ధారించండి.")} />
    <form className="card form-card field-grid" onSubmit={(event) => {
      event.preventDefault();
      const payload = new FormData(event.currentTarget);
      void perform(async () => {
        await openSession();
        const result = await webApi.request<{ id: string }>(scanPath, { method: "POST", body: payload }, undefined, 35000);
        open(result.id); list.reload();
      });
    }}>
      <label>{t("Bill language", "బిల్లు భాష")}<select name="language" value={language} onChange={(event) => setLanguage(event.target.value)}>
        <option value="te-IN">తెలుగు</option><option value="en-IN">English</option>
      </select></label>
      <label>{t("Receipt image or PDF (up to 8 MiB)", "రసీదు చిత్రం లేదా PDF (8 MiB వరకు)")}<input name="file" type="file" required accept=".jpg,.jpeg,.png,.pdf" /></label>
      <button className="primary" disabled={busy}>{t("Scan bill", "బిల్లు స్కాన్ చేయండి")}</button>
    </form>
    {scan?.state === "scanning" && <p role="status">{t("Waiting for Document AI.", "డాక్యుమెంట్ AI కోసం వేచి ఉంది.")}
      <button className="secondary ml-2" type="button" onClick={() => setAttempt((n) => n + 1)}>{t("Check status", "స్థితి చూడండి")}</button></p>}
    {scan?.state === "review" && draft && math && <section className="card form-card my-4">
      <h2>{t("Review receipt", "రసీదు పరిశీలించండి")}</h2>
      {scan.unreadable && <p role="status">{t("The scan may be incomplete. Enter missing details from the original or discard this draft.",
        "స్కాన్ అసంపూర్ణంగా ఉండవచ్చు. అసలు బిల్లు చూసి వివరాలు ఇవ్వండి లేదా ముసాయిదాను తొలగించండి.")}</p>}
      <a href={"/api/v1" + scanPath + "/" + id + "/attachment"} className="secondary inline-flex my-2">{t("Download original", "అసలు బిల్లు డౌన్‌లోడ్")}</a>
      <form className="field-grid" onSubmit={(event) => {
        event.preventDefault();
        if (!season || !math.ready) return;
        void perform(async () => {
          await webApi.request(scanPath + "/" + id + "/confirm", jsonRequest("POST", receiptBody(draft, season, included)));
          open(id); list.reload(); await refresh();
        });
      }}>
        <label>{t("Crop season", "పంట సీజన్")}<select required value={season ?? ""} onChange={(event) => setSeason(Number(event.target.value))}>
          <option value="">{t("Select crop season", "పంట సీజన్ ఎంచుకోండి")}</option>
          {data?.seasons.map((row) => <option key={row.id} value={row.id}>{row.crop} · {row.name}</option>)}
        </select></label>
        {headerFields.map(([key, en, te]) => <label key={key} className={mark(key) ? "receipt-uncertain" : undefined}>
          {t(en, te)} {mark(key) && <small> · {review}</small>}
          <input required={["shop", "purchase_date", "bill_total"].includes(key)} type={key === "purchase_date" ? "date" : "text"}
            value={draft[key]} onChange={(event) => setDraft({ ...draft, [key]: event.target.value })} />
        </label>)}
        {draft.items.map((item, index) => <fieldset key={index} className="field-grid card form-card">
          <legend>{t("Item", "వస్తువు")} {index + 1}</legend>
          {itemFields.map(([key, en, te]) => <label key={key} className={mark("items." + index + "." + key) ? "receipt-uncertain" : undefined}>
            {t(en, te)} {mark("items." + index + "." + key) && <small> · {review}</small>}
            <input value={item[key]} required={key === "product" || key === "total"} onChange={(event) => changeItem(index, { [key]: event.target.value })} />
          </label>)}
          <label>{t("Suggested expense category", "సూచించిన ఖర్చు వర్గం")}<select value={item.category} onChange={(event) => changeItem(index, { category: event.target.value as ScanItem["category"] })}>
            {categories.map((key) => <option key={key} value={key}>{t(...categoryNames[key])}</option>)}
          </select></label>
          <button className="secondary" type="button" onClick={() => setDraft({ ...draft, items: draft.items.filter((_, i) => i !== index) })}>{t("Remove line", "వరుస తొలగించండి")}</button>
        </fieldset>)}
        <button className="secondary" type="button" disabled={draft.items.length >= 50} onClick={() => setDraft({ ...draft, items: [...draft.items, { ...blankItem }] })}>{t("Add line", "వరుస జోడించండి")}</button>
        <label><input type="checkbox" checked={included} onChange={(event) => setIncluded(event.target.checked)} />
          {" "}{t("Line totals already include bill tax and discounts", "వరుస మొత్తాల్లోనే పన్ను, తగ్గింపు ఉన్నాయి")}</label>
        <p>{t("Calculated", "లెక్కించిన మొత్తం")} {formatPaise(math.expected)} · {t("Bill", "బిల్లు")} {formatPaise(math.billed)}</p>
        {!math.ready && <p role="status">{t("The calculated total must match the final bill amount.", "లెక్కించిన మొత్తం బిల్లు మొత్తానికి సమానంగా ఉండాలి.")}</p>}
        <p>{t("Confirm only if this bill is in INR and its expenses have not already been entered.", "ఇది రూపాయల బిల్లు, ఖర్చులు ఇంతకు ముందు నమోదు కాలేదని నిర్ధారించండి.")}</p>
        <button className="primary" disabled={!math.ready || !season || busy}>{t("Confirm and save expenses", "నిర్ధారించి ఖర్చులు సేవ్ చేయండి")}</button>
      </form>
    </section>}
    {!!id && scan?.state !== "confirmed" && <button className="secondary my-3" disabled={busy} onClick={() => void perform(async () => {
      await webApi.request(scanPath + "/" + id, { method: "DELETE" }); setId(""); setScan(undefined); setDraft(undefined); list.reload();
    })}>{t("Discard draft", "ముసాయిదా తొలగించండి")}</button>}
    {scan?.state === "confirmed" && <p role="status">{t("Receipt already saved to expenses.", "రసీదు ఖర్చుల్లో సేవ్ అయ్యింది.")} · {formatPaise(scan.saved.total_paise)}</p>}
    {error && <p className="farm-error" role="alert">{error}</p>}
    <section className="card form-card mt-4"><h2>{t("Receipt history", "రసీదుల చరిత్ర")}</h2>
      <LoadState error={list.error} retry={list.reload} loading={!list.data} empty={!list.data?.length ? t("No receipt scans yet.", "ఇంకా రసీదులు లేవు.") : undefined} />
      {list.data?.map((row) => <div key={row.id} className="farm-controls">
        {row.saved ? <><span>{row.saved.receipt.shop} · {row.saved.receipt.purchase_date} · {formatPaise(row.saved.total_paise)}</span>
          <a href={"/api/v1" + scanPath + "/" + row.id + "/attachment"}>{t("Download original", "అసలు బిల్లు డౌన్‌లోడ్")}</a></> :
          <button className="secondary" disabled={busy} onClick={() => open(row.id)}>{t("Resume scan", "స్కాన్ కొనసాగించండి")} · {row.id.slice(0, 6)}</button>}
      </div>)}
    </section>
  </>;
}
