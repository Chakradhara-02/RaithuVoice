import { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, Text, View } from "react-native";
import { randomUUID } from "expo-crypto";
import { jsonRequest, type createApi } from "../shared/api";
import { exactPaise, todayInIndia } from "../shared/expense-notebook";
import { actualColumns, actualReportPath, actualStatus, actualValue, efficiency, paymentAmountInput, saleDetails, unitLabel, units } from "../shared/finance";
import type { ActualReport, Buyer, FinanceResult, Payment, Pending, SaleDraft, SaleQuote, SaleRow, Translate, Unit } from "../shared/finance";
import { formatPaise, rupeeAmount, type Season } from "../shared/farm";
import { Action, Card, Field, forest, styles } from "./ui";

type Api = ReturnType<typeof createApi>;

function Lines({ rows }: { rows: [string, string][] }) {
  return <>{rows.map(([label, value]) => <Text key={label} style={styles.copy}>{label} · <Text style={styles.label}>{value}</Text></Text>)}</>;
}

export function MobileFinanceResult({ result, t }: { result: FinanceResult; t: Translate }) {
  return <View style={styles.expense}>
    <Text accessibilityRole="header" style={styles.label}>{result.title} · {formatPaise(result.total_paise)}</Text>
    {!!result.scope && <Text style={styles.copy}>{result.scope}</Text>}
    {result.start_on && <Text style={styles.copy}>{result.start_on} – {result.end_on}</Text>}
    <Lines rows={result.rows.map((row) => [row.label, formatPaise(row.amount_paise)])} />
    {result.entries?.map((row) => <Text key={row.id} style={styles.copy}>{row.day} · {row.crop} · {row.label} · {formatPaise(row.amount_paise)}</Text>)}
    {result.previous && <Text style={styles.copy}>{t("Previous period", "మునుపటి కాలం")} · {result.previous.start_on} – {result.previous.end_on} · {formatPaise(result.previous.amount_paise)}</Text>}
    {result.provisional && <Text style={styles.copy}>{t("Includes an open season. Results are to date.", "ఇంకా కొనసాగుతున్న సీజన్ ఉంది. ఇవి ఇప్పటివరకు ఉన్న లెక్కలు.")}</Text>}
  </View>;
}

function useFinanceTasks(t: Translate) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function run(action: () => Promise<void>, success = "") {
    setBusy(true); setError(""); setNotice("");
    try { await action(); setNotice(success); }
    catch (failure) { setError(failure instanceof Error ? failure.message : t("Request failed.", "అభ్యర్థన విఫలమైంది.")); }
    finally { setBusy(false); }
  }

  return { busy, error, notice, run, setError };
}

export function MobileSales({ api, seasons, t, openVoice }: { api: Api; seasons: Season[]; t: Translate; openVoice: () => void }) {
  const [buyers, setBuyers] = useState<Buyer[]>();
  const [sales, setSales] = useState<SaleRow[]>();
  const [pending, setPending] = useState<Pending[]>();
  const [actual, setActual] = useState<ActualReport>();
  const [selected, setSelected] = useState<number>();
  const [history, setHistory] = useState<Payment[]>();
  const [offset, setOffset] = useState(0);
  const [entry, setEntry] = useState(false);
  const [season, setSeason] = useState<number>();
  const [buyer, setBuyer] = useState<number | "new">("new");
  const [name, setName] = useState("");
  const [contact, setContact] = useState("");
  const [quantity, setQuantity] = useState("");
  const [unit, setUnit] = useState<Unit>("quintal");
  const [price, setPrice] = useState("");
  const [received, setReceived] = useState("");
  const [on, setOn] = useState(todayInIndia);
  const [due, setDue] = useState("");
  const [quote, setQuote] = useState<{ value: SaleQuote; id: string }>();
  const [paymentAmount, setPaymentAmount] = useState("");
  const [paymentDate, setPaymentDate] = useState(todayInIndia);
  const [payment, setPayment] = useState<{ amount_paise: number; received_on: string; request_id: string }>();
  const task = useFinanceTasks(t);
  const selectedPending = pending?.find((row) => row.sale_id === selected);
  const selectedSale = sales?.find((row) => row.id === selected);
  const selectedRecord = selectedPending ?? selectedSale;
  const balance = selectedRecord?.pending_paise ?? 0;

  const fetchAll = useCallback(async () => {
    const [b, s, p, a] = await Promise.all([api.request<Buyer[]>("/farm/buyers?limit=200"),
      api.request<SaleRow[]>("/farm/sales-ledger?offset=" + offset), api.request<Pending[]>("/farm/pending-payments"),
      api.request<ActualReport>("/farm/reports/actual")]);
    setBuyers(b); setSales(s); setPending(p); setActual(a);
  }, [api, offset]);
  const setError = task.setError;
  useEffect(() => { void fetchAll().catch((error: Error) => setError(error.message)); }, [fetchAll, setError]);

  function showPayments(id: number) {
    setSelected(id); setHistory(undefined); setPayment(undefined); setPaymentAmount(""); setPaymentDate(todayInIndia());
    void task.run(async () => setHistory(await api.request<Payment[]>("/farm/sales/" + id + "/payments")));
  }

  function preview() {
    if (!season || !rupeeAmount.test(price) || (received && !rupeeAmount.test(received))) {
      task.setError(t("Choose a season and enter valid amounts.", "సీజన్ ఎంచుకుని సరైన మొత్తాలు ఇవ్వండి."));
      return;
    }
    const input: SaleDraft = { season_id: season, buyer_id: buyer === "new" ? undefined : buyer,
      buyer_name: buyer === "new" ? name.trim() : undefined, buyer_contact: buyer === "new" ? contact.trim() || undefined : undefined,
      quantity, unit, price_paise: exactPaise(price), received_paise: exactPaise(received), sale_on: on, due_on: due || undefined };
    void task.run(async () => {
      const value = await api.request<SaleQuote>("/farm/sales/quote", jsonRequest("POST", input));
      setQuote({ value, id: randomUUID() });
    });
  }

  function confirmSale() {
    if (!quote) return;
    void task.run(async () => {
      await api.request("/farm/sales/confirm", jsonRequest("POST", { sale: quote.value.sale, request_id: quote.id, confirmed: true }));
      setQuote(undefined); setEntry(false); setQuantity(""); setPrice(""); setReceived(""); setDue(""); setName(""); setContact("");
      await fetchAll();
    }, t("Sale saved.", "అమ్మకం సేవ్ అయ్యింది."));
  }

  function confirmPayment() {
    if (!payment || selected === undefined) return;
    void task.run(async () => {
      await api.request("/farm/sales/" + selected + "/payments", jsonRequest("POST", { ...payment, confirmed: true }));
      setPayment(undefined); setPaymentAmount("");
      setHistory(await api.request<Payment[]>("/farm/sales/" + selected + "/payments"));
      await fetchAll();
    }, t("Payment saved.", "చెల్లింపు సేవ్ అయ్యింది."));
  }

  return <Card title={t("Income and crop sales", "ఆదాయం, పంట అమ్మకాలు")}>
    {actual && <Lines rows={actualColumns(t).filter(([key]) =>
      key === "sales_paise" || key === "cash_paise" || key === "sale_cash_paise" || key === "pending_paise")
      .map(([key, label]) => [label, formatPaise(actual.totals[key])])} />}
    <View style={styles.row}>
      <Action label={t("Voice sale", "మాట్లాడి అమ్మకం")} onPress={openVoice} disabled={task.busy} />
      <Action label={t("Manual sale", "అమ్మకం నమోదు")} onPress={() => { setSeason(seasons[0]?.id); setEntry(true); }} secondary disabled={!seasons.length || task.busy || entry} />
      <Action label={t("Refresh", "తాజా వివరాలు")} onPress={() => void task.run(fetchAll)} secondary disabled={task.busy} />
    </View>
    {entry && <View style={styles.expense}>
      {quote ? <>
        <Text accessibilityRole="header" style={styles.label}>{t("Confirm crop sale", "పంట అమ్మకం నిర్ధారించండి")}</Text>
        <Lines rows={saleDetails(quote.value, t)} />
        <Action label={t("Confirm and save sale", "నిర్ధారించి అమ్మకం సేవ్ చేయండి")} onPress={confirmSale} disabled={task.busy} />
        <Action label={t("Edit draft", "వివరాలు మార్చండి")} onPress={() => setQuote(undefined)} disabled={task.busy} secondary />
      </> : <>
        <Text style={styles.label}>{t("Crop season", "పంట సీజన్")}</Text>
        <View style={styles.row}>{seasons.map((row) => <Action key={row.id} label={row.crop + " · " + row.name}
          onPress={() => setSeason(row.id)} secondary={season !== row.id} disabled={task.busy} />)}</View>
        <Text style={styles.label}>{t("Buyer", "కొనుగోలుదారు")}</Text>
        <View style={styles.row}>
          <Action label={t("New buyer", "కొత్త కొనుగోలుదారు")} onPress={() => setBuyer("new")} secondary={buyer !== "new"} disabled={task.busy} />
          {buyers?.map((row) => <Action key={row.id} label={row.name} onPress={() => setBuyer(row.id)} secondary={buyer !== row.id} disabled={task.busy} />)}
        </View>
        {buyer === "new" && <>
          <Field label={t("Buyer name", "కొనుగోలుదారు పేరు")} value={name} onChangeText={setName} maxLength={80} editable={!task.busy} />
          <Field label={t("Buyer contact", "కొనుగోలుదారు సంప్రదింపు")} value={contact} onChangeText={setContact} maxLength={80} editable={!task.busy} />
        </>}
        <Field label={t("Quantity", "పరిమాణం")} value={quantity} onChangeText={setQuantity} keyboardType="decimal-pad" editable={!task.busy} />
        <View style={styles.row}>{units.map((value) => <Action key={value} label={unitLabel(value, t)}
          onPress={() => setUnit(value)} secondary={value !== unit} disabled={task.busy} />)}</View>
        <Field label={t("Unit price (₹)", "యూనిట్ ధర (₹)")} value={price} onChangeText={setPrice} keyboardType="decimal-pad" editable={!task.busy} />
        <Field label={t("Received on sale date (₹)", "అమ్మిన రోజున అందినది (₹)")} value={received} onChangeText={setReceived} keyboardType="decimal-pad" editable={!task.busy} />
        <Field label={t("Sale date (YYYY-MM-DD)", "అమ్మిన తేదీ (YYYY-MM-DD)")} value={on} onChangeText={setOn} editable={!task.busy} />
        <Field label={t("Due date (YYYY-MM-DD)", "గడువు (YYYY-MM-DD)")} value={due} onChangeText={setDue} editable={!task.busy} />
        <Action label={t("Review sale", "అమ్మకం పరిశీలించండి")} onPress={preview} disabled={task.busy} />
        <Action label={t("Cancel", "రద్దు")} onPress={() => setEntry(false)} disabled={task.busy} secondary />
      </>}
    </View>}
    {!!task.error && <Text accessibilityRole="alert" style={styles.error}>{task.error}</Text>}
    {!!task.notice && <Text accessibilityLiveRegion="polite" style={styles.label}>{task.notice}</Text>}
    {(task.busy || (!sales && !task.error)) && <ActivityIndicator color={forest} />}
    <Text accessibilityRole="header" style={styles.label}>{t("Pending payments", "రావాల్సిన చెల్లింపులు")}</Text>
    {pending?.length === 0 && <Text style={styles.copy}>{t("No pending payments.", "బకాయిలు లేవు.")}</Text>}
    {pending?.map((row) => <View key={row.sale_id} style={styles.expense}>
      <Text style={styles.label}>{row.buyer} · {row.crop} / {row.season}</Text>
      <Lines rows={[[t("Sale date", "అమ్మిన తేదీ"), row.sale_on], [t("Due date", "గడువు"), row.due_on ?? "—"],
        [t("Received", "అందినది"), formatPaise(row.paid_paise)], [t("Pending", "బకాయి"), formatPaise(row.pending_paise)]]} />
      <Action label={t("Open payments", "చెల్లింపులు చూడండి")} secondary disabled={task.busy || !!payment} onPress={() => showPayments(row.sale_id)} />
    </View>)}
    {selected !== undefined && <View style={styles.expense}>
      <Text accessibilityRole="header" style={styles.label}>{t("Payment history", "చెల్లింపుల చరిత్ర")} · {selectedRecord?.buyer ?? "#" + selected}</Text>
      {selectedRecord && <Text style={styles.copy}>{selectedRecord.crop} / {selectedRecord.season} · {selectedRecord.sale_on} · {t("Pending", "బకాయి")} {formatPaise(balance)}</Text>}
      {history?.map((row) => <Text key={row.id} style={styles.copy}>{row.received_on} · {formatPaise(row.amount_paise)}</Text>)}
      {history?.length === 0 && <Text style={styles.copy}>{t("No payments yet.", "చెల్లింపులు లేవు.")}</Text>}
      {balance > 0 && (payment ? <>
        <Text style={styles.label}>{payment.received_on} · {formatPaise(payment.amount_paise)}</Text>
        <Action label={t("Confirm payment", "చెల్లింపు నిర్ధారించండి")} onPress={confirmPayment} disabled={task.busy} />
        <Action label={t("Cancel", "రద్దు")} onPress={() => setPayment(undefined)} disabled={task.busy} secondary />
      </> : <>
        <Field label={t("Payment amount (₹)", "చెల్లింపు మొత్తం (₹)")} value={paymentAmount} onChangeText={setPaymentAmount} keyboardType="decimal-pad" />
        <Action label={t("Use full balance", "మొత్తం బకాయి వాడండి") + " · " + formatPaise(balance)} secondary disabled={task.busy}
          onPress={() => setPaymentAmount(paymentAmountInput(balance))} />
        <Field label={t("Received date (YYYY-MM-DD)", "అందిన తేదీ (YYYY-MM-DD)")} value={paymentDate} onChangeText={setPaymentDate} />
        <Action label={t("Review payment", "చెల్లింపు పరిశీలించండి")} disabled={task.busy} onPress={() => {
          const amount_paise = exactPaise(paymentAmount);
          if (amount_paise <= 0 || amount_paise > balance) {
            task.setError(t("Enter an amount within the outstanding balance.", "బకాయికి మించని మొత్తం ఇవ్వండి."));
            return;
          }
          task.setError(""); setPayment({ amount_paise, received_on: paymentDate, request_id: randomUUID() });
        }} />
      </>)}
    </View>}
    <Text accessibilityRole="header" style={styles.label}>{t("Sales history", "అమ్మకాల చరిత్ర")}</Text>
    {sales?.length === 0 && <Text style={styles.copy}>{t("No sales recorded.", "అమ్మకాలు నమోదు కాలేదు.")}</Text>}
    {sales?.map((row) => <View key={row.id} style={styles.expense}>
      <Text style={styles.label}>{row.crop} / {row.season} · {row.buyer}</Text>
      <Text style={styles.copy}>{row.sale_on} {row.contact ? " · " + row.contact : ""}</Text>
      {!!row.unit && row.quantity_milli !== null && row.price_paise !== null && <Text style={styles.copy}>
        {row.quantity_milli / 1000} {unitLabel(row.unit, t)} × {formatPaise(row.price_paise)}
      </Text>}
      <Lines rows={[[t("Booked", "అమ్మకం విలువ"), formatPaise(row.amount_paise)], [t("Received", "అందినది"), formatPaise(row.paid_paise)],
        [t("Pending", "బకాయి"), formatPaise(row.pending_paise)]]} />
      <Action label={t("Open payments", "చెల్లింపులు చూడండి")} secondary disabled={task.busy || !!payment} onPress={() => showPayments(row.id)} />
    </View>)}
    <View style={styles.row}>
      {offset > 0 && <Action label={t("Previous", "ముందు")} secondary onPress={() => setOffset(offset - 25)} />}
      {sales?.length === 25 && <Action label={t("Next", "తర్వాత")} secondary onPress={() => setOffset(offset + 25)} />}
    </View>
  </Card>;
}

export function MobileActual({ api, t }: { api: Api; t: Translate }) {
  const [report, setReport] = useState<ActualReport>();
  const [from, setFrom] = useState("");
  const [through, setThrough] = useState("");
  const [path, setPath] = useState("/farm/reports/actual");
  const [group, setGroup] = useState<"seasons" | "crops" | "months">("seasons");
  const [selected, setSelected] = useState<number>();
  const [area, setArea] = useState("");
  const [harvest, setHarvest] = useState("");
  const [closed, setClosed] = useState(false);
  const task = useFinanceTasks(t);
  const setError = task.setError;
  const load = useCallback(async () => setReport(await api.request<ActualReport>(path)), [api, path]);
  useEffect(() => { void load().catch((error: Error) => setError(error.message)); }, [load, setError]);
  const season = report?.seasons.find((row) => row.season_id === selected);
  const totals = season ?? report?.totals;
  const columns = actualColumns(t);
  const filtered = path.includes("?");
  const rows = group === "seasons" ? (season ? [season] : report?.seasons ?? []).map((row) => ({
    ...row, label: row.crop + " / " + row.season + " · " + (row.completed ? t("Closed", "పూర్తయింది") : t("Open", "కొనసాగుతోంది")),
  })) : report?.[group] ?? [];
  return <Card title={t("Actual profit and loss", "వాస్తవ లాభనష్టాలు")}>
    <Text style={styles.copy}>{t("Recorded profit uses booked crop sales minus cultivation costs. Open seasons show results to date.",
      "నమోదైన లాభం = పంట అమ్మకాల విలువ − సాగు ఖర్చులు. కొనసాగుతున్న సీజన్‌కు ఇవి ఇప్పటి లెక్కలు.")}</Text>
    <Field label={t("From date (YYYY-MM-DD)", "ప్రారంభ తేదీ (YYYY-MM-DD)")} value={from} onChangeText={setFrom} editable={!task.busy} />
    <Field label={t("Through date (YYYY-MM-DD)", "చివరి తేదీ (YYYY-MM-DD)")} value={through} onChangeText={setThrough} editable={!task.busy} />
    <View style={styles.row}>
      <Action label={t("Apply dates", "తేదీలు వర్తింపజేయండి")} disabled={task.busy || !report && !task.error} onPress={() => {
        try {
          const destination = actualReportPath(from.trim(), through.trim(), t);
          if (destination !== path) { setReport(undefined); setSelected(undefined); setPath(destination); }
          else if (!report) void task.run(load);
          task.setError("");
        } catch (error) { task.setError((error as Error).message); }
      }} />
      {filtered && <Action label={t("All dates", "అన్ని తేదీలు")} secondary disabled={!report && !task.error} onPress={() => {
        setFrom(""); setThrough(""); setReport(undefined); setSelected(undefined); setPath("/farm/reports/actual"); task.setError("");
      }} />}
    </View>
    {totals && !!actualStatus(totals, t) && <Text style={styles.copy}>{actualStatus(totals, t)}</Text>}
    {totals && <Lines rows={columns.map(([key, label]) => [label, actualValue(totals, key)])} />}
    <View style={styles.row}>{(["seasons", "crops", "months"] as const).map((key) =>
      <Action key={key} label={{ seasons: t("Seasons", "సీజన్లు"), crops: t("Crops", "పంటలు"), months: t("Months", "నెలలు") }[key]}
        onPress={() => { setGroup(key); setSelected(undefined); }} secondary={group !== key} disabled={task.busy} />)}</View>
    {(group === "months" || filtered) && <Text style={styles.copy}>{t("Pending balances are current, grouped by sale month.", "ప్రస్తుత బకాయిలు అమ్మిన నెల ప్రకారం చూపుతాం.")}</Text>}
    {group === "seasons" && !!report?.seasons.length && <View style={styles.row}>
      <Action label={t("All seasons", "అన్ని సీజన్లు")} onPress={() => setSelected(undefined)} secondary={selected !== undefined} disabled={task.busy} />
      {report.seasons.map((row) => <Action key={row.season_id} label={row.crop + " · " + row.season}
        onPress={() => { setSelected(row.season_id); setArea(row.area_acres ?? ""); setHarvest(row.harvest_kg ?? ""); setClosed(!!row.completed); }}
        secondary={selected !== row.season_id} disabled={task.busy} />)}
    </View>}
    {rows.map((row) => <View key={row.label} style={styles.expense}>
      <Text accessibilityRole="header" style={styles.label}>{row.label}</Text>
      {!!actualStatus(row, t) && <Text style={styles.copy}>{actualStatus(row, t)}</Text>}
      <Lines rows={columns.map(([key, label]) => [label, actualValue(row, key)])} />
    </View>)}
    {report && !rows.length && <Text style={styles.copy}>{t("No records to compare.", "పోల్చడానికి నమోదులు లేవు.")}</Text>}
    {filtered && <Text style={styles.copy}>{t("Choose all dates to view production-based costs and profit per acre.", "ఉత్పత్తి ఖర్చులు, ఎకరాకు లాభం కోసం అన్ని తేదీలు ఎంచుకోండి.")}</Text>}
    {season && report?.whole_season && <View style={styles.expense}>
      <Text accessibilityRole="header" style={styles.label}>{t("Production and cost measures", "ఉత్పత్తి, ఖర్చు లెక్కలు")}</Text>
      <Lines rows={efficiency(season, t)} />
      <Field label={t("Cultivated area (acres)", "సాగు విస్తీర్ణం (ఎకరాలు)")} value={area} onChangeText={setArea} keyboardType="decimal-pad" />
      <Field label={t("Recorded harvest (kg)", "నమోదైన దిగుబడి (కిలోలు)")} value={harvest} onChangeText={setHarvest} keyboardType="decimal-pad" />
      <Action label={closed ? t("Season complete", "సీజన్ పూర్తయింది") : t("Season open", "సీజన్ కొనసాగుతోంది")}
        onPress={() => setClosed(!closed)} secondary disabled={task.busy} />
      <Action label={t("Save production details", "ఉత్పత్తి వివరాలు సేవ్ చేయండి")} disabled={task.busy} onPress={() => void task.run(async () => {
        await api.request("/farm/seasons/" + season.season_id + "/production", jsonRequest("PUT", {
          area_acres: area.trim() || null, harvest_kg: harvest.trim() || null, completed: closed,
        }));
        await load();
      }, t("Production details saved.", "ఉత్పత్తి వివరాలు సేవ్ అయ్యాయి."))} />
    </View>}
    {!!task.error && <Text accessibilityRole="alert" style={styles.error}>{task.error}</Text>}
    {!!task.notice && <Text accessibilityLiveRegion="polite" style={styles.label}>{task.notice}</Text>}
    {(task.busy || (!report && !task.error)) && <ActivityIndicator color={forest} />}
    <Action label={t("Refresh", "తాజా వివరాలు")} secondary disabled={task.busy || !report && !task.error} onPress={() => void task.run(load)} />
  </Card>;
}
