import { randomUUID } from "expo-crypto";
import { useRef, useState } from "react";
import { Alert, Text, View } from "react-native";
import { jsonRequest, type createApi } from "../shared/api";
import { categories, formatPaise } from "../shared/farm";
import type { Expense, ExpenseInput, Language, Season, WorkspaceData } from "../shared/farm";
import { bilingualExpense, categoryTitle, displays, exactPaise, expenseNotebook, expenseTitle, periods, todayInIndia } from "../shared/expense-notebook";
import type { Display, Period } from "../shared/expense-notebook";
import { Action, Card, Field, styles } from "./ui";

type Translate = (en: string, te: string) => string;

export function ExpenseFields({ item, onChange, seasons, mode, t, disabled }: {
  item: ExpenseInput; onChange: (change: Partial<ExpenseInput>) => void; seasons: Season[];
  mode: Display; t: Translate; disabled: boolean;
}) {
  return <>
    <Text style={styles.label}>{t("Crop season", "పంట సీజన్")}</Text>
    <View style={styles.row}>{seasons.map((season) =>
      <Action key={season.id} label={season.crop + " · " + season.name} secondary={item.season_id !== season.id}
        onPress={() => onChange({ season_id: season.id })} disabled={disabled} />)}</View>
    <Text style={styles.label}>{t("Category", "వర్గం")}</Text>
    <View style={styles.row}>{categories.map((category) =>
      <Action key={category} label={categoryTitle(category, mode)} secondary={category !== item.category}
        onPress={() => onChange({ category })} disabled={disabled} />)}</View>
    <Field label={t("Amount (₹)", "మొత్తం (₹)")} value={item.amount_rupees} onChangeText={(amount_rupees) => onChange({ amount_rupees })}
      editable={!disabled} keyboardType="decimal-pad" maxLength={12} />
    <Field label={t("Date (YYYY-MM-DD)", "తేదీ (YYYY-MM-DD)")} value={item.spent_on} onChangeText={(spent_on) => onChange({ spent_on })}
      editable={!disabled} maxLength={10} />
    <Field label={t("Description", "వివరణ") + " · తెలుగు"} value={item.description_te ?? ""} maxLength={80} editable={!disabled}
      onChangeText={(description_te) => onChange({ description_te, description: description_te || item.description_en || "" })} />
    <Field label={t("Description", "వివరణ") + " · English"} value={item.description_en ?? ""} maxLength={80} editable={!disabled}
      onChangeText={(description_en) => onChange({ description_en, description: description_en || item.description_te || "" })} />
  </>;
}

export function MobileNotebook({ data, api, refresh, language, openVoice }: {
  data: WorkspaceData; api: ReturnType<typeof createApi>; refresh: () => Promise<void>; language: Language; openVoice: () => void;
}) {
  const t: Translate = (en, te) => language === "en" ? en : te;
  const [mode, setMode] = useState<Display>();
  const display = mode ?? language;
  const blank = (): ExpenseInput => ({ description: "", category: "seeds", season_id: data.seasons[0]?.id ?? 0,
    amount_rupees: "", spent_on: todayInIndia() });
  const retry = useRef<{ payload: string; id: string } | null>(null);
  const [draft, setDraft] = useState<ExpenseInput>();
  const [editing, setEditing] = useState<number>();
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("");
  const [crop, setCrop] = useState("");
  const [season, setSeason] = useState("");
  const [period, setPeriod] = useState<Period>("week");
  const [filters, setFilters] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const ledger = expenseNotebook(data.expenses, query, category, season, crop, period);

  async function mutate(task: () => Promise<unknown>, success: string) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await task();
      setNotice(success);
      await refresh();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : t("Could not complete the request.", "అభ్యర్థన పూర్తి కాలేదు."));
    } finally { setBusy(false); }
  }

  function edit(item: Expense) {
    setEditing(item.id);
    setDraft({ description: item.description, description_te: item.description_te, description_en: item.description_en,
      category: item.category, season_id: item.season_id, spent_on: item.spent_on,
      amount_rupees: String(Math.floor(item.amount_paise / 100)) + "." + String(item.amount_paise % 100).padStart(2, "0") });
  }

  function save() {
    if (!draft || !draft.description.trim() || !draft.season_id || !exactPaise(draft.amount_rupees)) {
      setError(t("Enter a description, amount, and crop season.", "వివరణ, మొత్తం, పంట సీజన్ నమోదు చేయండి."));
      return;
    }
    const input = bilingualExpense(draft);
    const commit = () => void mutate(async () => {
      if (editing) await api.request("/farm/expenses/" + editing, jsonRequest("PUT", input));
      else {
        const payload = JSON.stringify(input);
        if (retry.current?.payload !== payload) retry.current = { payload, id: randomUUID() };
        await api.createExpense(input, retry.current.id);
        retry.current = null;
      }
      setEditing(undefined);
      setDraft(undefined);
    }, t("Expense saved.", "ఖర్చు సేవ్ అయ్యింది."));
    if (editing) Alert.alert(t("Save changes?", "మార్పులు సేవ్ చేయాలా?"), undefined, [
      { text: t("Cancel", "రద్దు"), style: "cancel" }, { text: t("Save", "సేవ్ చేయండి"), onPress: commit },
    ]);
    else commit();
  }

  function remove(id: number) {
    Alert.alert(t("Delete this expense?", "ఈ ఖర్చును తొలగించాలా?"), undefined, [
      { text: t("Cancel", "రద్దు"), style: "cancel" }, { text: t("Delete", "తొలగించండి"), style: "destructive",
        onPress: () => void mutate(async () => {
          await api.request("/farm/expenses/" + id, { method: "DELETE" });
          if (editing === id) { setDraft(undefined); setEditing(undefined); }
        }, t("Expense deleted.", "ఖర్చు తొలగించబడింది.")) },
    ]);
  }

  return <Card title={t("Digital expense notebook", "డిజిటల్ ఖర్చుల పుస్తకం")}>
    <View style={styles.row}>
      <Action label={t("Add by voice", "మాట్లాడి జోడించండి")} onPress={openVoice} />
      <Action label={t("Manual entry", "చేతితో నమోదు")} secondary onPress={() => { setEditing(undefined); setDraft(blank()); }} disabled={!data.seasons.length || busy} />
    </View>
    {!data.seasons.length && <Text style={styles.copy}>{t("Add a crop season on the web first.", "ముందు వెబ్‌లో పంట సీజన్ జోడించండి.")}</Text>}
    {draft && <View style={styles.expense}>
      <Text style={styles.label}>{editing ? t("Edit expense", "ఖర్చు మార్చండి") : t("New expense", "కొత్త ఖర్చు")}</Text>
      <ExpenseFields item={draft} onChange={(change) => setDraft({ ...draft, ...change })} seasons={data.seasons} mode={display} t={t} disabled={busy} />
      <View style={styles.row}>
        <Action label={t("Save expense", "ఖర్చు సేవ్ చేయండి")} onPress={save} disabled={busy} />
        <Action label={t("Cancel", "రద్దు")} secondary onPress={() => { setDraft(undefined); setEditing(undefined); }} disabled={busy} />
      </View>
    </View>}
    {!!error && <Text accessibilityRole="alert" style={styles.error}>{error}</Text>}
    {!!notice && <Text accessibilityLiveRegion="polite" style={styles.copy}>{notice}</Text>}
    <View style={styles.row}>{displays.map(([value, label]) =>
      <Action key={value} label={label} secondary={display !== value} onPress={() => setMode(value)} />)}</View>
    <Field label={t("Search expenses", "ఖర్చులు వెతకండి")} value={query} onChangeText={setQuery} />
    <Action label={filters ? t("Hide filters", "ఫిల్టర్లు దాచండి") : t("Show filters", "ఫిల్టర్లు చూడండి")}
      onPress={() => setFilters(!filters)} secondary />
    {filters && <>
      <Text style={styles.label}>{t("Category", "వర్గం")}</Text>
      <View style={styles.row}>
        <Action label={t("All", "అన్నీ")} secondary={!!category} onPress={() => setCategory("")} />
        {categories.map((key) => <Action key={key} label={categoryTitle(key, display)} secondary={key !== category} onPress={() => setCategory(key)} />)}
      </View>
      <Text style={styles.label}>{t("Crop", "పంట")}</Text>
      <View style={styles.row}>
        <Action label={t("All", "అన్నీ")} secondary={!!crop} onPress={() => setCrop("")} />
        {[...new Set(data.seasons.map((item) => item.crop))].map((key) => <Action key={key} label={key} secondary={key !== crop} onPress={() => setCrop(key)} />)}
      </View>
      <Text style={styles.label}>{t("Crop season", "పంట సీజన్")}</Text>
      <View style={styles.row}>
        <Action label={t("All", "అన్నీ")} secondary={!!season} onPress={() => setSeason("")} />
        {data.seasons.map((item) => <Action key={item.id} label={item.crop + " · " + item.name}
          secondary={String(item.id) !== season} onPress={() => setSeason(String(item.id))} />)}
      </View>
    </>}
    <Text style={styles.label}>{t("Matching total", "సరిపోలిన మొత్తం")} · {formatPaise(ledger.total)}</Text>
    <View style={styles.row}>{periods.map(([key, en, te]) =>
      <Action key={key} label={t(en, te)} secondary={period !== key} onPress={() => setPeriod(key)} />)}</View>
    {period === "week" && <Text style={styles.copy}>{t("Week starting Monday", "సోమవారం మొదలయ్యే వారం")}</Text>}
    {ledger.periods.map(({ label, total }) => <Text key={label} style={styles.copy}>{label} · {formatPaise(total)}</Text>)}
    {ledger.categories.length > 0 && <Text style={styles.label}>{t("Category totals", "వర్గాల మొత్తాలు")}</Text>}
    {ledger.categories.map(({ label, total }) => <Text key={label} style={styles.copy}>{categoryTitle(label, display)} · {formatPaise(total)}</Text>)}
    {!ledger.count && <Text style={styles.copy}>{t("No matching expenses.", "సరిపోలిన ఖర్చులు లేవు.")}</Text>}
    {ledger.days.map((group) => <View key={group.label} style={styles.expense}>
      <Text accessibilityRole="header" style={styles.label}>{group.label} · {formatPaise(group.total)}</Text>
      {group.entries.map((item) => <View key={item.id} style={styles.expense}>
        <Text style={styles.label}>{expenseTitle(item, display)} · {formatPaise(item.amount_paise)}</Text>
        <Text style={styles.copy}>{categoryTitle(item.category, display)} · {item.crop} / {item.season}</Text>
        <View style={styles.row}>
          <Action label={t("Edit", "మార్చండి")} secondary disabled={busy} onPress={() => edit(item)} />
          <Action label={t("Delete", "తొలగించండి")} secondary disabled={busy} onPress={() => remove(item.id)} />
        </View>
      </View>)}
    </View>)}
  </Card>;
}
