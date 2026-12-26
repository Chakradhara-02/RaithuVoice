"use client";

import Link from "next/link";
import { useState } from "react";
import { jsonRequest, webApi } from "../../shared/api";
import { actualColumns, actualReportPath, actualStatus, actualValue, efficiency, paymentAmountInput, saleDetails, unitLabel, units } from "../../shared/finance";
import type { ActualReport, Buyer, FinanceResult, Payment, Pending, SaleDraft, SaleQuote, SaleRow, Unit } from "../../shared/finance";
import { formatPaise, useFarmData } from "./farm-data";
import { read } from "./farm-pages";
import { DataTable, fixedPoint, LoadState, localDate, useRecords } from "./records-ui";
import { useLanguage } from "./workspace";

export function VoiceFinance({ result }: { result: FinanceResult }) {
  const { t } = useLanguage();
  return <section className="action-preview">
    <h3>{result.title} · {formatPaise(result.total_paise)}</h3>
    {result.scope && <p>{result.scope}</p>}
    {result.start_on && <p>{result.start_on} – {result.end_on}</p>}
    {!result.record_count && <p>{t("No matching records.", "సరిపోలిన నమోదులు లేవు.")}</p>}
    {!!result.rows.length && <DataTable title={result.title} columns={[t("Group", "వర్గం"), t("Amount", "మొత్తం")]}
      rows={result.rows.map((row) => [row.label, formatPaise(row.amount_paise)])} />}
    {!!result.entries?.length && <DataTable title={t("Latest matching expenses", "తాజా సరిపడిన ఖర్చులు")}
      columns={[t("Date", "తేదీ"), t("Expense", "ఖర్చు"), t("Crop", "పంట"), t("Amount", "మొత్తం")]}
      rows={result.entries.map((row) => [row.day, row.label, row.crop, formatPaise(row.amount_paise)])} />}
    {result.previous && <p>{t("Previous period", "మునుపటి కాలం")} · {result.previous.start_on} – {result.previous.end_on} · {formatPaise(result.previous.amount_paise)}</p>}
    {result.provisional && <p>{t("Includes an open season. Results are to date.", "ఇంకా కొనసాగుతున్న సీజన్ ఉంది. ఇవి ఇప్పటివరకు ఉన్న లెక్కలు.")}</p>}
  </section>;
}

export function SalesDesk({ onChanged }: { onChanged: () => void }) {
  const { t } = useLanguage();
  const { data, refresh } = useFarmData();
  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState<number>();
  const [buyerChoice, setBuyerChoice] = useState("");
  const [quote, setQuote] = useState<{ draft: SaleQuote; id: string }>();
  const [payment, setPayment] = useState<{ sale: number; amount_paise: number; received_on: string; request_id: string }>();
  const [paymentAmount, setPaymentAmount] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [failure, setFailure] = useState("");
  const buyers = useRecords<Buyer[]>("/farm/buyers?limit=200");
  const sales = useRecords<SaleRow[]>("/farm/sales-ledger?offset=" + offset);
  const pending = useRecords<Pending[]>("/farm/pending-payments");
  const actual = useRecords<ActualReport>("/farm/reports/actual");
  const payments = useRecords<Payment[]>("/farm/sales/" + selected + "/payments", selected !== undefined);
  const selectedSale = sales.data?.find((row) => row.id === selected);
  const selectedPending = pending.data?.find((row) => row.sale_id === selected);
  const selectedRecord = selectedPending ?? selectedSale;
  const balance = selectedRecord?.pending_paise ?? 0;

  function showPayments(id: number) {
    if (id === selected) return;
    setSelected(id);
    setPaymentAmount("");
  }

  async function perform(task: () => Promise<void>) {
    setBusy(true); setFailure(""); setNotice("");
    try { await task(); }
    catch (error) { setFailure(error instanceof Error ? error.message : t("Request failed.", "అభ్యర్థన విఫలమైంది.")); }
    finally { setBusy(false); }
  }

  function reload() {
    sales.reload(); pending.reload(); actual.reload(); buyers.reload(); payments.reload();
    onChanged(); void refresh();
  }

  return <section aria-label={t("Crop sales", "పంట అమ్మకాలు")} className="mt-4">
    <div className="metric-grid">{actual.data && actualColumns(t).filter(([key]) =>
      key === "sales_paise" || key === "sale_cash_paise" || key === "pending_paise").map(([key, label]) =>
      <div key={key} className="card stat"><div><span>{label}</span><strong>{formatPaise(actual.data!.totals[key])}</strong></div></div>)}</div>
    <div className="farm-grid mt-4">
      <section className="card form-card">
        <h2>{t("Record a crop sale", "పంట అమ్మకం నమోదు చేయండి")}</h2>
        <Link className="secondary inline-flex my-3" href="/voice">{t("Record by voice", "మాట్లాడి నమోదు చేయండి")}</Link>
        {!data?.seasons.length ? <p>{t("Add a crop season first.", "ముందు పంట సీజన్ జోడించండి.")}</p> :
          <form className="field-grid" onSubmit={(event) => {
            event.preventDefault();
            const form = event.currentTarget;
            const fields = new FormData(form);
            void perform(async () => {
              const buyer = read(fields, "buyer");
              const sale: SaleDraft = {
                season_id: Number(read(fields, "season")), buyer_id: buyer === "new" ? undefined : Number(buyer),
                buyer_name: buyer === "new" ? read(fields, "name") : undefined,
                buyer_contact: buyer === "new" ? read(fields, "contact") || undefined : undefined,
                quantity: read(fields, "quantity"), unit: read(fields, "unit") as Unit,
                price_paise: fixedPoint(read(fields, "price"), 2), received_paise: fixedPoint(read(fields, "received") || "0", 2),
                sale_on: read(fields, "on"), due_on: read(fields, "due") || undefined,
              };
              const draft = await webApi.request<SaleQuote>("/farm/sales/quote", jsonRequest("POST", sale));
              setQuote({ draft, id: crypto.randomUUID() });
            });
          }}>
            <fieldset disabled={busy || !!quote} className="field-grid">
              <label>{t("Crop season", "పంట సీజన్")}<select name="season" required>
                <option value="">{t("Select a season", "సీజన్ ఎంచుకోండి")}</option>
                {data.seasons.map((season) => <option key={season.id} value={season.id}>{season.crop} · {season.name}</option>)}
              </select></label>
              <label>{t("Buyer", "కొనుగోలుదారు")}<select name="buyer" value={buyerChoice} required onChange={(e) => setBuyerChoice(e.target.value)}>
                <option value="">{t("Select a buyer", "కొనుగోలుదారుని ఎంచుకోండి")}</option>
                <option value="new">{t("New buyer", "కొత్త కొనుగోలుదారు")}</option>
                {buyers.data?.map((buyer) => <option key={buyer.id} value={buyer.id}>{buyer.name}</option>)}
              </select></label>
              {buyerChoice === "new" && <>
                <label>{t("New buyer name", "కొత్త కొనుగోలుదారు పేరు")}<input name="name" required maxLength={80} /></label>
                <label>{t("Buyer contact", "కొనుగోలుదారు సంప్రదింపు")}<input name="contact" maxLength={80} /></label>
              </>}
              <div className="farm-grid">
                <label>{t("Quantity", "పరిమాణం")}<input name="quantity" inputMode="decimal" required /></label>
                <label>{t("Unit", "యూనిట్")}<select name="unit" defaultValue="quintal">{units.map((unit) => <option key={unit} value={unit}>{unitLabel(unit, t)}</option>)}</select></label>
                <label>{t("Unit price (₹)", "యూనిట్ ధర (₹)")}<input name="price" inputMode="decimal" required /></label>
                <label>{t("Received on sale date (₹)", "అమ్మిన రోజున అందినది (₹)")}<input name="received" inputMode="decimal" defaultValue="0" /></label>
                <label>{t("Sale date", "అమ్మిన తేదీ")}<input type="date" name="on" defaultValue={localDate()} required /></label>
                <label>{t("Payment due date", "చెల్లింపు గడువు")}<input type="date" name="due" /></label>
              </div>
              <button className="primary">{t("Review sale", "అమ్మకం పరిశీలించండి")}</button>
            </fieldset>
            {quote && <div className="action-preview">
              <h3>{t("Confirm crop sale", "పంట అమ్మకం నిర్ధారించండి")}</h3>
              <dl>{saleDetails(quote.draft, t).map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
              <div className="farm-controls">
                <button type="button" className="primary" disabled={busy} onClick={(event) => {
                  const form = event.currentTarget.form;
                  void perform(async () => {
                    await webApi.request("/farm/sales/confirm", jsonRequest("POST", {
                      sale: quote.draft.sale, request_id: quote.id, confirmed: true,
                    }));
                    form?.reset(); setBuyerChoice(""); setQuote(undefined); reload(); setNotice(t("Sale saved.", "అమ్మకం సేవ్ అయ్యింది."));
                  });
                }}>{t("Confirm and save sale", "నిర్ధారించి అమ్మకం సేవ్ చేయండి")}</button>
                <button type="button" className="secondary" disabled={busy} onClick={() => setQuote(undefined)}>{t("Edit draft", "వివరాలు మార్చండి")}</button>
              </div>
            </div>}
          </form>}
      </section>
      <section className="card form-card">
        <h2>{t("Pending payments", "రావాల్సిన చెల్లింపులు")}</h2>
        <LoadState error={pending.error} retry={pending.reload} loading={!pending.data} empty={!pending.data?.length ? t("No pending payments.", "బకాయిలు లేవు.") : undefined} />
        {!!pending.data?.length && <DataTable title={t("Pending payments", "రావాల్సిన చెల్లింపులు")}
          columns={[t("Buyer", "కొనుగోలుదారు"), t("Crop season", "పంట సీజన్"), t("Sale date", "అమ్మిన తేదీ"),
            t("Due date", "గడువు"), t("Received", "అందినది"), t("Balance", "బకాయి"), t("Action", "చర్య")]}
          rows={pending.data.map((row) => [row.buyer, row.crop + " / " + row.season, row.sale_on, row.due_on ?? "—",
            formatPaise(row.paid_paise), formatPaise(row.pending_paise),
            <button key={row.sale_id} type="button" className="secondary" disabled={busy || !!payment} onClick={() => showPayments(row.sale_id)}>{t("Open payments", "చెల్లింపులు చూడండి")}</button>])} />}
        {selected !== undefined && <div className="mt-4" key={selected}>
          <h3>{t("Payment history", "చెల్లింపుల చరిత్ర")} · {selectedRecord?.buyer ?? "#" + selected}</h3>
          {selectedRecord && <p>{selectedRecord.crop} / {selectedRecord.season} · {selectedRecord.sale_on} · {t("Pending", "బకాయి")} {formatPaise(balance)}</p>}
          <LoadState error={payments.error} retry={payments.reload} loading={!payments.data} empty={!payments.data?.length ? t("No payments yet.", "చెల్లింపులు లేవు.") : undefined} />
          {!!payments.data?.length && <DataTable title={t("Payment history", "చెల్లింపుల చరిత్ర")} columns={[t("Date", "తేదీ"), t("Received", "అందినది")]}
            rows={payments.data.map((row) => [row.received_on, formatPaise(row.amount_paise)])} />}
          {balance > 0 && <form className="field-grid mt-3" onSubmit={(event) => {
            event.preventDefault();
            const fields = new FormData(event.currentTarget);
            try {
              const amount = fixedPoint(read(fields, "amount"), 2);
              if (amount <= 0 || amount > balance) {
                throw new Error(t("Enter an amount within the pending balance.", "బకాయికి మించని మొత్తం ఇవ్వండి."));
              }
              setPayment({ sale: selected, amount_paise: amount, received_on: read(fields, "on"), request_id: crypto.randomUUID() });
              setFailure("");
            } catch (error) { setFailure((error as Error).message); }
          }}>
            <fieldset className="field-grid" disabled={busy || !!payment}>
              <label>{t("Payment amount (₹)", "చెల్లింపు మొత్తం (₹)")}<input name="amount" inputMode="decimal" value={paymentAmount}
                onChange={(event) => setPaymentAmount(event.target.value)} required /></label>
              <button type="button" className="secondary" onClick={() => setPaymentAmount(paymentAmountInput(balance))}>
                {t("Use full balance", "మొత్తం బకాయి వాడండి")} · {formatPaise(balance)}</button>
              <label>{t("Received date", "అందిన తేదీ")}<input name="on" type="date" defaultValue={localDate()} required /></label>
              <button className="primary">{t("Review payment", "చెల్లింపు పరిశీలించండి")}</button>
            </fieldset>
            {payment && <div className="action-preview">
              <p>{payment.received_on} · {formatPaise(payment.amount_paise)}</p>
              <button type="button" className="primary" disabled={busy} onClick={(event) => {
                const form = event.currentTarget.form;
                void perform(async () => {
                  const { sale, ...details } = payment;
                  await webApi.request("/farm/sales/" + sale + "/payments", jsonRequest("POST", { ...details, confirmed: true }));
                  form?.reset(); setPaymentAmount(""); setPayment(undefined); reload(); setNotice(t("Payment saved.", "చెల్లింపు సేవ్ అయ్యింది."));
                });
              }}>{t("Confirm payment", "చెల్లింపు నిర్ధారించండి")}</button>
              <button type="button" className="secondary" disabled={busy} onClick={() => setPayment(undefined)}>{t("Cancel", "రద్దు")}</button>
            </div>}
          </form>}
        </div>}
      </section>
    </div>
    {failure && <p className="farm-error" role="alert">{failure}</p>}
    {notice && <p role="status">{notice}</p>}
    <section className="card form-card mt-4">
      <h2>{t("Sales history", "అమ్మకాల చరిత్ర")}</h2>
      <LoadState error={sales.error} retry={sales.reload} loading={!sales.data} empty={!sales.data?.length ? t("No sales recorded.", "అమ్మకాలు నమోదు కాలేదు.") : undefined} />
      {!!sales.data?.length && <DataTable title={t("Sales history", "అమ్మకాల చరిత్ర")}
        columns={[t("Date", "తేదీ"), t("Crop season", "పంట సీజన్"), t("Buyer", "కొనుగోలుదారు"), t("Quantity / price", "పరిమాణం / ధర"),
          t("Booked", "విలువ"), t("Received", "అందినది"), t("Pending", "బకాయి"), t("History", "చరిత్ర")]}
        rows={sales.data.map((row) => [row.sale_on, row.crop + " / " + row.season, row.buyer + (row.contact ? " · " + row.contact : ""),
          row.unit && row.quantity_milli != null && row.price_paise != null
            ? (row.quantity_milli / 1000) + " " + unitLabel(row.unit, t) + " × " + formatPaise(row.price_paise) : "—",
          formatPaise(row.amount_paise), formatPaise(row.paid_paise), formatPaise(row.pending_paise),
          <button key={row.id} type="button" className="secondary" disabled={busy || !!payment} onClick={() => showPayments(row.id)}>{t("Open payments", "చెల్లింపులు చూడండి")}</button>])} />}
      <div className="farm-controls">
        {offset > 0 && <button type="button" className="secondary" onClick={() => setOffset(offset - 25)}>{t("Previous", "ముందు")}</button>}
        {sales.data?.length === 25 && <button type="button" className="secondary" onClick={() => setOffset(offset + 25)}>{t("Next", "తర్వాత")}</button>}
      </div>
    </section>
  </section>;
}

export function ActualProfit() {
  const { t } = useLanguage();
  const [range, setRange] = useState({ start: "", end: "" });
  const [path, setPath] = useState("/farm/reports/actual");
  const [rangeError, setRangeError] = useState("");
  const report = useRecords<ActualReport>(path);
  const filtered = path.includes("?");
  const [dimension, setDimension] = useState<"seasons" | "crops" | "months">("seasons");
  const [season, setSeason] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const selected = report.data?.seasons.find((row) => String(row.season_id) === season);
  const totals = selected ?? report.data?.totals;
  const columns = actualColumns(t);
  const rows = dimension === "seasons" ? (selected ? [selected] : report.data?.seasons ?? []).map((row) => ({
    label: row.crop + " / " + row.season + " · " + (row.completed ? t("Closed", "పూర్తయింది") : t("Open", "కొనసాగుతోంది")), ...row,
  })) : report.data?.[dimension] ?? [];
  const maximum = rows.reduce((max, row) => Math.max(max, row.sales_paise, row.expenses_paise), 1);
  return <section className="card form-card my-4" aria-label={t("Actual profit and loss", "వాస్తవ లాభనష్టాలు")}>
    <h2>{t("Actual profit and loss", "వాస్తవ లాభనష్టాలు")}</h2>
    <p>{t("Recorded profit = booked crop sales minus recorded cultivation costs. Payments received are reported separately. Open seasons show results to date.",
      "నమోదైన లాభం = పంట అమ్మకాల విలువ − సాగు ఖర్చులు. అందిన చెల్లింపులు విడిగా ఉంటాయి. కొనసాగుతున్న సీజన్‌కు ఇప్పటివరకు ఉన్న లెక్కలు కనిపిస్తాయి.")}</p>
    <form className="field-grid my-3" onSubmit={(event) => {
      event.preventDefault();
      try {
        setPath(actualReportPath(range.start, range.end, t));
        setSeason(""); setRangeError("");
      } catch (error) { setRangeError((error as Error).message); }
    }}>
      <div className="report-toolbar">
        <label>{t("From date", "ప్రారంభ తేదీ")} <input type="date" value={range.start} onChange={(event) => setRange({ ...range, start: event.target.value })} /></label>
        <label>{t("Through date", "చివరి తేదీ")} <input type="date" value={range.end} onChange={(event) => setRange({ ...range, end: event.target.value })} /></label>
        <button className="secondary">{t("Apply dates", "తేదీలు వర్తింపజేయండి")}</button>
        {filtered && <button type="button" className="secondary" onClick={() => {
          setPath("/farm/reports/actual"); setRange({ start: "", end: "" }); setRangeError(""); setSeason("");
        }}>{t("All dates", "అన్ని తేదీలు")}</button>}
      </div>
      {rangeError && <p role="alert">{rangeError}</p>}
    </form>
    <LoadState error={report.error} retry={report.reload} loading={!report.data} empty={!report.data?.seasons.length
      ? filtered ? t("No transactions in this date range.", "ఈ తేదీలలో లావాదేవీలు లేవు.") : t("Add a crop season first.", "ముందు పంట సీజన్ జోడించండి.") : undefined} />
    {totals && actualStatus(totals, t) && <p role="status">{actualStatus(totals, t)}</p>}
    {totals && <div className="metric-grid my-3">{columns.map(([key, label]) => <div className="card stat" key={key}>
      <div><span>{label}</span><strong>{actualValue(totals, key)}</strong></div></div>)}</div>}
    {!!report.data?.seasons.length && <div className="report-toolbar">
      <label>{t("Compare by", "పోలిక విధానం")} <select value={dimension} onChange={(event) => { setDimension(event.target.value as typeof dimension); setSeason(""); }}>
        <option value="seasons">{t("Season", "సీజన్")}</option><option value="crops">{t("Crop", "పంట")}</option><option value="months">{t("Month", "నెల")}</option>
      </select></label>
      {dimension === "seasons" && <label>{filtered ? t("Crop season", "పంట సీజన్") : t("Production details for season", "సీజన్ ఉత్పత్తి వివరాలు")} <select value={season} onChange={(event) => { setSeason(event.target.value); setMessage(""); }}>
        <option value="">{t("All seasons", "అన్ని సీజన్లు")}</option>{report.data.seasons.map((row) => <option key={row.season_id} value={row.season_id}>{row.crop} · {row.season}</option>)}
      </select></label>}
    </div>}
    {(dimension === "months" || filtered) && <p>{t("Sales and expenses use transaction dates. Pending balances are current, grouped by sale month.",
      "అమ్మకాలు, ఖర్చులు వాటి తేదీల ప్రకారం ఉంటాయి. ప్రస్తుత బకాయిలు అమ్మిన నెల ప్రకారం ఉంటాయి.")}</p>}
    {!!rows.length && <DataTable title={t("Recorded financial comparison", "నమోదైన ఆర్థిక పోలిక")}
      columns={[t("Group", "వర్గం"), t("Status", "స్థితి"), ...columns.map(([, label]) => label)]}
      rows={rows.map((row) => [row.label, actualStatus(row, t) || "—", ...columns.map(([key]) => actualValue(row, key))])} />}
    {maximum > 1 && <details className="my-3"><summary>{t("Compare booked sales and cultivation costs", "అమ్మకాలు, సాగు ఖర్చుల పోలిక")}</summary>
      <ul className="estimate-bars">{rows.slice(0, 12).map((row) => <li key={row.label}><h3>{row.label}</h3>
        {([["revenue", columns[1][1], row.sales_paise], ["costs", columns[0][1], row.expenses_paise]] as const).map(([kind, label, value]) =>
          <div key={kind} className="chart-line"><span>{label}</span><b>{formatPaise(value)}</b>
            <div className="chart-track" aria-hidden="true"><i className={kind} style={{ width: value * 100 / maximum + "%" }} /></div>
          </div>)}
      </li>)}</ul></details>}
    {filtered && <p>{t("Choose all dates to view production-based costs and profit per acre.", "ఉత్పత్తి ఖర్చులు, ఎకరాకు లాభం కోసం అన్ని తేదీలు ఎంచుకోండి.")}</p>}
    {selected && report.data?.whole_season && <div className="farm-grid my-3">
      <form key={selected.season_id} className="field-grid" onSubmit={async (event) => {
        event.preventDefault();
        const fields = new FormData(event.currentTarget);
        setBusy(true); setMessage("");
        try {
          await webApi.request("/farm/seasons/" + selected.season_id + "/production", jsonRequest("PUT", {
            area_acres: read(fields, "area") || null, harvest_kg: read(fields, "harvest") || null, completed: fields.has("completed"),
          }));
          report.reload(); setMessage(t("Production details saved.", "ఉత్పత్తి వివరాలు సేవ్ అయ్యాయి."));
        } catch (error) { setMessage((error as Error).message); }
        finally { setBusy(false); }
      }}>
        <label>{t("Cultivated area (acres)", "సాగు విస్తీర్ణం (ఎకరాలు)")}<input name="area" inputMode="decimal" defaultValue={selected.area_acres ?? ""} /></label>
        <label>{t("Recorded harvest (kg)", "నమోదైన దిగుబడి (కిలోలు)")}<input name="harvest" inputMode="decimal" defaultValue={selected.harvest_kg ?? ""} /></label>
        <label><input name="completed" type="checkbox" defaultChecked={!!selected.completed} /> {t("Season complete", "సీజన్ పూర్తయింది")}</label>
        <button className="primary" disabled={busy}>{t("Save production details", "ఉత్పత్తి వివరాలు సేవ్ చేయండి")}</button>
        {message && <p role="status">{message}</p>}
      </form>
      <div><h3>{t("Production and cost measures", "ఉత్పత్తి, ఖర్చు లెక్కలు")}</h3>
        <DataTable title={t("Production and cost measures", "ఉత్పత్తి, ఖర్చు లెక్కలు")} columns={[t("Measure", "కొలత"), t("Value", "విలువ")]} rows={efficiency(selected, t)} />
        <p>{t("A dash indicates missing area or harvest, zero harvest, or zero cultivation cost for return calculations.",
          "గీత అంటే విస్తీర్ణం లేదా దిగుబడి నమోదు కాలేదు, దిగుబడి సున్నా, లేదా రాబడి లెక్కకు సాగు ఖర్చు సున్నా.")}</p>
      </div>
    </div>}
  </section>;
}
