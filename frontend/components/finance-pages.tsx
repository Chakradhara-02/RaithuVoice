"use client";

import Link from "next/link";
import { useState } from "react";
import { ArrowDownRight, ArrowUpRight, Download, Scale } from "lucide-react";
import { Heading, read } from "./farm-pages";
import { formatPaise, rupeeInput, useFarmData } from "./farm-data";
import { DataTable, fixedPoint, LoadState, localDate, useRecords } from "./records-ui";
import { useLanguage } from "./workspace";
import { ActualProfit, SalesDesk } from "./live-finance";
import { jsonRequest, webApi } from "../../shared/api";

type Totals = { sales_paise: number; expenses_paise: number; income_paise: number; budget_paise: number; net_paise: number };
type Statement = { totals: Totals; seasons: (Totals & { crop: string; season: string; season_id: number })[] };
type Buyer = { id: number; name: string; contact?: string };
type Movement = { id: number; amount_paise: number; category: string; description_te: string; description_en: string; season_id: number; sale_on?: string; received_on?: string; buyer_id?: number; sale_id?: number; due_on?: string };

export function useStatement() {
  return useRecords<Statement>("/farm/reports/financial");
}

export function FinanceSummary({ totals }: { totals?: Totals }) {
  const { t } = useLanguage();
  const cards = [
    { label: t("Income received", "అందిన ఆదాయం"), value: totals?.income_paise, icon: ArrowDownRight, color: "sage" },
    { label: t("Recorded expenses", "నమోదైన ఖర్చులు"), value: totals?.expenses_paise, icon: ArrowUpRight, color: "earth" },
    { label: t("Net cash result", "నికర నగదు ఫలితం"), value: totals?.net_paise, icon: Scale, color: "sand" },
  ];
  return <div className="metric-grid">{cards.map(({ label, value, icon: Icon, color }) => <div className="card stat" key={label}>
    <span className={`tile-icon ${color}`}><Icon size={21} /></span>
    <div><span>{label}</span><strong className={value !== undefined && value < 0 ? "loss-number" : undefined}>{value === undefined ? "—" : formatPaise(value)}</strong></div>
  </div>)}</div>;
}

export function IncomePage() {
  const { t, locale } = useLanguage();
  const { data } = useFarmData();
  const [mode, setMode] = useState<"income" | "buyers">("buyers");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [failure, setFailure] = useState("");
  const [editing, setEditing] = useState<Movement | Buyer>();
  const [offset, setOffset] = useState(0);
  const statement = useStatement();
  const buyers = useRecords<Buyer[]>("/farm/buyers?limit=200");
  const entries = useRecords<(Movement | Buyer)[]>(`/farm/${mode}?limit=25&offset=${offset}`);
  const modes = { income: t("Payments & income", "చెల్లింపులు, ఆదాయం"), buyers: t("Buyers", "కొనుగోలుదారులు") };
  const selected = editing && "description_en" in editing ? editing : undefined;
  const buyer = editing && "name" in editing ? editing : undefined;
  const canEnter = mode === "buyers" || Boolean(data?.seasons.length);
  function refresh() {
    for (const resource of [statement, buyers, entries]) resource.reload();
  }
  return <>
    <Heading title={t("Income & sales", "ఆదాయం, అమ్మకాలు")} subtitle={t("Record crop sales, track buyers and see what is still owed.", "పంట అమ్మకాలు, కొనుగోలుదారులు, బకాయిలను నమోదు చేయండి.")} />
    <FinanceSummary totals={statement.data?.totals} />
    <LoadState error={statement.error} retry={statement.reload} loading={!statement.data} />
    <SalesDesk onChanged={refresh} />
    <div className="section-heading"><h2>{t("Buyers and other income", "కొనుగోలుదారులు, ఇతర ఆదాయం")}</h2></div>
    <div className="segment-bar">{(["income", "buyers"] as const).map((item) =>
      <button className="secondary" type="button" key={item} aria-pressed={item === mode} disabled={busy} onClick={() => {
        setMode(item); setEditing(undefined); setOffset(0); setFailure(""); setNotice("");
      }}>{modes[item]}</button>)}</div>
    <div className="farm-grid mt-4">
      <section className="card form-card">
        <h2>{editing ? t("Edit record", "వివరం మార్చండి") : t("Add record", "వివరం నమోదు చేయండి")}</h2>
        {!canEnter && <LoadState empty={t("Add a crop season on Farms & crops first.", "ముందుగా పొలాలు, పంటల పేజీలో సీజన్ జోడించండి.")} />}
        {canEnter && <form className="field-grid" key={`${mode}-${editing?.id ?? "new"}`} onSubmit={async (event) => {
          event.preventDefault();
          const form = event.currentTarget;
          const values = new FormData(form);
          setFailure(""); setNotice(""); setBusy(true);
          try {
            let body: object;
            if (mode === "buyers") body = { name: read(values, "name"), contact: read(values, "contact") || null };
            else {
              const row = {
                season_id: Number(read(values, "season")), category: read(values, "category"),
                amount_paise: fixedPoint(read(values, "amount"), 2),
                description_te: read(values, "te"), description_en: read(values, "en"),
              };
              body = { ...row, received_on: read(values, "date"), sale_id: selected?.sale_id ?? null };
            }
            await webApi.request(`/farm/${mode}${editing ? "/" + editing.id : ""}`, jsonRequest(editing ? "PUT" : "POST", body));
            form.reset(); setEditing(undefined); setNotice(t("Record saved.", "వివరం సేవ్ అయ్యింది.")); refresh();
          } catch (error) { setFailure(error instanceof Error ? error.message : t("Save failed.", "సేవ్ కాలేదు.")); }
          finally { setBusy(false); }
        }}>
          {mode === "buyers" ? <>
            <label>{t("Buyer name", "కొనుగోలుదారు పేరు")}<input name="name" maxLength={80} required defaultValue={buyer?.name} /></label>
            <label>{t("Contact", "సంప్రదింపు")}<input name="contact" maxLength={80} defaultValue={buyer?.contact} /></label>
          </> : <>
            <label>{t("Crop season", "పంట సీజన్")}<select name="season" required defaultValue={selected?.season_id ?? ""}><option value="" disabled>{t("Select a season", "సీజన్ ఎంచుకోండి")}</option>{data?.seasons.map((item) => <option key={item.id} value={item.id}>{item.crop} · {item.name}</option>)}</select></label>
            <div className="farm-grid">
              <label>{t("Amount (₹)", "మొత్తం (₹)")}<input name="amount" inputMode="decimal" required defaultValue={selected ? rupeeInput(selected.amount_paise) : ""} /></label>
              <label>{t("Category", "వర్గం")}<input name="category" maxLength={80} required defaultValue={selected?.category ?? ""} /></label>
              <label>{t("Date", "తేదీ")}<input name="date" type="date" required defaultValue={selected?.sale_on ?? selected?.received_on ?? localDate()} /></label>
            </div>
            <label>{t("Telugu description", "తెలుగు వివరణ")}<input name="te" required maxLength={500} defaultValue={selected?.description_te} /></label>
            <label>{t("English description", "ఇంగ్లీషు వివరణ")}<input name="en" required maxLength={500} defaultValue={selected?.description_en} /></label>
          </>}
          <div className="farm-controls"><button className="primary" disabled={busy}>{busy ? t("Saving…", "సేవ్ అవుతోంది…") : t("Save record", "వివరం సేవ్ చేయండి")}</button>{editing && <button type="button" className="secondary" onClick={() => setEditing(undefined)}>{t("Cancel", "రద్దు")}</button>}</div>
        </form>}
        {failure && <p className="farm-error" role="alert">{failure}</p>}{notice && <p className="form-notice" role="status">{notice}</p>}
      </section>
      <section className="card form-card">
        <h2>{modes[mode]}</h2>
        <LoadState error={entries.error || buyers.error} retry={refresh} loading={!entries.data} empty={!entries.data?.length ? t("No records yet.", "ఇంకా వివరాలు లేవు.") : undefined} />
        <ul className="expense-list">{entries.data?.map((item) => <li key={item.id}>
          <div className="grow min-w-0"><strong className="break-words">{"name" in item ? item.name : locale === "te" ? item.description_te : item.description_en}</strong>
          <small>{"name" in item ? item.contact : `${item.sale_on ?? item.received_on} · ${formatPaise(item.amount_paise)}`}</small></div>
          <button className="secondary" type="button" disabled={busy} onClick={() => { setEditing(item); setFailure(""); }}>{t("Edit", "మార్చండి")}</button>
        </li>)}</ul>
        <div className="farm-controls mt-3">{offset > 0 && <button className="secondary" type="button" onClick={() => setOffset(offset - 25)}>{t("Previous", "ముందు")}</button>}
          {entries.data?.length === 25 && <button className="secondary" type="button" onClick={() => setOffset(offset + 25)}>{t("Next", "తర్వాత")}</button>}</div>
      </section>
    </div>
  </>;
}

export function FinancialReport({ exportable = false }: { exportable?: boolean }) {
  const { t } = useLanguage();
  const statement = useStatement();
  const [season, setSeason] = useState("");
  const rows = statement.data?.seasons.filter((row) => !season || String(row.season_id) === season);
  const max = Math.max(1, ...(rows ?? []).map((row) => Math.max(row.income_paise, row.expenses_paise)));
  const totals = season ? rows?.[0] : statement.data?.totals;
  const columns = [t("Season", "సీజన్"), t("Crop", "పంట"), t("Booked sales", "నమోదైన అమ్మకాలు"), t("Cash received", "అందిన నగదు"), t("Expenses", "ఖర్చులు"), t("Net cash", "నికర నగదు"), t("Budget", "బడ్జెట్")];
  function download() {
    const escape = (value: string) => `"${(/^[\s]*[=+@-]/.test(value) ? "'" + value : value).replaceAll('"', '""')}"`;
    const amount = (paise: number) => {
      const absolute = BigInt(Math.abs(paise));
      return `${paise < 0 ? "-" : ""}${absolute / 100n}.${String(absolute % 100n).padStart(2, "0")}`;
    };
    const csv = [["Season", "Crop", "Sales INR", "Received INR", "Expenses INR", "Net INR", "Budget INR"].map(escape).join(","),
      ...(rows ?? []).map((row) => [escape(row.season), escape(row.crop), ...[row.sales_paise, row.income_paise, row.expenses_paise, row.net_paise, row.budget_paise].map(amount)].join(","))].join("\r\n");
    const url = URL.createObjectURL(new Blob(["\ufeff", csv], { type: "text/csv;charset=utf-8" }));
    const link = document.createElement("a"); link.href = url; link.download = "raithuvoice-financial-report.csv"; link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  return <section aria-label={t("Financial statement", "ఆర్థిక నివేదిక")}>
    {exportable ? <Heading title={t("Reports", "నివేదికలు")} subtitle={t("Review and download your recorded farm finances by season.", "సీజన్ వారీగా మీ పొలం లెక్కలను చూసి డౌన్‌లోడ్ చేయండి.")} /> :
      <Heading title={t("Profit & loss", "లాభనష్టాలు")} subtitle={t("Review recorded cash flow and compare future crop estimates.", "నమోదైన నగదు లెక్కలు, పంట అంచనాలు చూడండి.")} />}
    <ActualProfit />
    <FinanceSummary totals={totals} />
    <div className="section-heading"><h2>{t("Recorded cash flow", "నమోదైన నగదు లెక్కలు")}</h2>{!exportable && <Link href="/reports">{t("Open reports", "నివేదికలు తెరవండి")}</Link>}</div>
    <p className="storage-note mb-4">{t("Net cash = income actually received minus recorded expenses. Unpaid sales are shown separately.", "నికర నగదు = అందిన ఆదాయం − నమోదైన ఖర్చులు. చెల్లించని అమ్మకాలు విడిగా చూపుతాం.")}</p>
    <div className="card form-card">
      <LoadState error={statement.error} retry={statement.reload} loading={!statement.data} empty={!rows?.length ? t("Add a crop season to see a report.", "నివేదిక కోసం పంట సీజన్ జోడించండి.") : undefined} />
      {!!statement.data?.seasons.length && <div className="report-toolbar">
        <label>{t("Crop season", "పంట సీజన్")} <select value={season} onChange={(event) => setSeason(event.target.value)}><option value="">{t("All seasons", "అన్ని సీజన్లు")}</option>{statement.data.seasons.map((row) => <option key={row.season_id} value={row.season_id}>{row.crop} · {row.season}</option>)}</select></label>
        {exportable && <button className="secondary inline-flex items-center gap-2" type="button" onClick={download}><Download size={16} />{t("Download CSV", "CSV డౌన్‌లోడ్")}</button>}
      </div>}
      {!!rows?.length && <DataTable title={t("Season totals", "సీజన్ మొత్తాలు")} columns={columns} rows={rows.map((row) =>
        [row.season, row.crop, ...[row.sales_paise, row.income_paise, row.expenses_paise, row.net_paise, row.budget_paise].map(formatPaise)])} />}
    </div>
    {!!rows?.some((row) => row.income_paise || row.expenses_paise) && <div className="card form-card mt-4">
      <h2>{t("Income and expenses by season", "సీజన్ వారీ ఆదాయం, ఖర్చులు")}</h2>
      <ul className="estimate-bars">{rows.map((row) => <li key={row.season_id}><h3>{row.crop} · {row.season}</h3>
        {([["revenue", t("Received", "ఆదాయం"), row.income_paise], ["costs", t("Expenses", "ఖర్చులు"), row.expenses_paise]] as const).map(([kind, label, value]) => <div key={kind} className="chart-line"><span>{label}</span><b>{formatPaise(value)}</b><div className="chart-track" aria-hidden="true"><i className={kind} style={{ width: `${value * 100 / max}%` }} /></div></div>)}
      </li>)}</ul>
    </div>}
  </section>;
}
