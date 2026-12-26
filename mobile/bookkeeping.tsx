import { useEffect, useRef, useState } from "react";
import { ActivityIndicator, Image, Text, View } from "react-native";
import { setAudioModeAsync, useAudioPlayer, useAudioPlayerStatus } from "expo-audio";
import { File, Paths } from "expo-file-system";
import { randomUUID } from "expo-crypto";
import * as ImagePicker from "expo-image-picker";
import { jsonRequest, type createApi } from "../shared/api";
import type { AssistantAnswer } from "../shared/assistant";
import { blankItem, headerFields, itemFields, receiptBody, receiptMath, scanPath, watchScan } from "../shared/bookkeeping";
import type { BudgetReport, Draft, Scan, ScanItem, ScanList } from "../shared/bookkeeping";
import { exactPaise } from "../shared/expense-notebook";
import { categories, categoryNames, formatPaise, rupeeAmount } from "../shared/farm";
import type { Category, Season } from "../shared/farm";
import type { Translate } from "../shared/finance";
import { Action, Card, Field, forest, styles } from "./ui";

type Api = ReturnType<typeof createApi>;

function remove(file?: File) {
  try { if (file?.exists) file.delete(); } catch { /* Temporary cache can be cleared by the OS. */ }
}

export function MobileBudget({ api, seasons, t, language, openVoice }: {
  api: Api; seasons: Season[]; t: Translate; language: "en" | "te"; openVoice: () => void;
}) {
  const [chosen, setChosen] = useState<number>();
  const [category, setCategory] = useState<Category | null>(null);
  const [amount, setAmount] = useState("");
  const [report, setReport] = useState<BudgetReport>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [answer, setAnswer] = useState<AssistantAnswer>();
  const player = useAudioPlayer();
  const status = useAudioPlayerStatus(player);
  const audio = useRef<File>(undefined);
  const season = chosen ?? seasons[0]?.id;
  const path = "/farm/seasons/" + season + "/budget";
  useEffect(() => {
    if (!season) return;
    let active = true;
    void api.request<BudgetReport>(path).then((value) => { if (active) setReport(value); })
      .catch((failure: Error) => { if (active) setError(failure.message); });
    return () => { active = false; };
  }, [api, path, season]);
  useEffect(() => () => remove(audio.current), []);

  async function perform(task: () => Promise<void>) {
    setBusy(true); setError("");
    try { await task(); } catch (failure) { setError((failure as Error).message); }
    finally { setBusy(false); }
  }

  const highest = Math.max(1, ...report?.months.map((row) => row.amount_paise) ?? []);
  return <Card title={t("Budget and expense analytics", "బడ్జెట్, ఖర్చుల విశ్లేషణ")}>
    <Action label={t("Set a budget by voice", "మాట్లాడి బడ్జెట్ పెట్టండి")} onPress={openVoice} disabled={busy} />
    {!season && <Text style={styles.copy}>{t("Add a crop season first.", "ముందు పంట సీజన్ జోడించండి.")}</Text>}
    <View style={styles.row}>{seasons.map((row) => <Action key={row.id} label={row.crop + " · " + row.name} secondary={season !== row.id}
      disabled={busy} onPress={() => { if (season !== row.id) { setReport(undefined); setAnswer(undefined); setError(""); setChosen(row.id); } }} />)}</View>
    {!!season && <>
      <Text style={styles.label}>{t("Budget category", "బడ్జెట్ వర్గం")}</Text>
      <View style={styles.row}>
        <Action label={t("Total cultivation budget", "మొత్తం సాగు బడ్జెట్")} secondary={category !== null} disabled={busy} onPress={() => setCategory(null)} />
        {categories.map((key) => <Action key={key} label={t(...categoryNames[key])} secondary={category !== key}
          disabled={busy} onPress={() => setCategory(key)} />)}
      </View>
      <Field label={t("Planned amount (₹)", "బడ్జెట్ మొత్తం (₹)")} value={amount} onChangeText={setAmount} keyboardType="decimal-pad" editable={!busy} />
      <Action label={t("Save budget limit", "బడ్జెట్ సేవ్ చేయండి")} disabled={busy || !rupeeAmount.test(amount)} onPress={() => void perform(async () => {
        setReport(await api.request<BudgetReport>(path, jsonRequest("PUT", { category, amount_paise: exactPaise(amount) })));
        setAnswer(undefined); setAmount("");
      })} />
    </>}
    {report && <>
      {[report.total, ...report.categories].map((row) => <View key={row.category ?? "total"} style={styles.expense}>
        <Text style={styles.label}>{row.category ? t(...categoryNames[row.category]) : t("Total cultivation budget", "మొత్తం సాగు బడ్జెట్")}</Text>
        <Text style={styles.copy}>{t("Spent", "ఖర్చు")} {formatPaise(row.spent_paise)} · {t("Planned", "బడ్జెట్")} {row.planned_paise === null ? "—" : formatPaise(row.planned_paise)}</Text>
        {row.planned_paise !== null && <View accessible={false} style={{ backgroundColor: "#e2e5d7", height: 8 }}>
          <View style={{ backgroundColor: row.overspent_paise ? "#a34829" : forest, height: 8,
            width: (Math.min(1, row.spent_paise / Math.max(1, row.planned_paise)) * 100) + "%" }} />
        </View>}
        {row.remaining_paise !== null && <Text style={row.overspent_paise ? styles.error : styles.copy}>
          {row.overspent_paise ? t("Over budget", "బడ్జెట్ దాటింది") : t("Remaining", "మిగిలింది")} · {formatPaise(Math.abs(row.remaining_paise))}
        </Text>}
      </View>)}
      <Text style={styles.copy}>{t("Cost per acre", "ఎకరాకు ఖర్చు")} · {report.cost_per_acre_rupees === null ? "—" : "₹" + report.cost_per_acre_rupees}</Text>
      {report.previous && <Text style={styles.copy}>{t("Previous completed season", "గత పూర్తయిన సీజన్")} · {report.previous.season} · {formatPaise(report.previous.spent_paise)}
        {" · "}{t("Difference", "తేడా")} {formatPaise(report.previous.difference_paise)}</Text>}
      {!!report.unusual.length && <Text accessibilityRole="header" style={styles.label}>{t("Spending to review", "పరిశీలించాల్సిన ఖర్చు")}</Text>}
      {report.unusual.map((row) => <Text key={row.category} accessibilityLiveRegion="polite" style={styles.copy}>{t(...categoryNames[row.category])} · {formatPaise(row.spent_paise)}
        {" · "}{t("Previous monthly median", "గత నెలల మధ్య విలువ")} {formatPaise(row.baseline_paise)}</Text>)}
      <Text accessibilityRole="header" style={styles.label}>{t("Monthly expenses", "నెలవారీ ఖర్చులు")}</Text>
      {report.months.map((row) => <View key={row.month}>
        <Text style={styles.copy}>{row.month} · {formatPaise(row.amount_paise)}</Text>
        <View accessible={false} style={{ backgroundColor: "#e2e5d7", height: 6 }}>
          <View style={{ backgroundColor: forest, height: 6, width: (row.amount_paise / highest * 100) + "%" }} />
        </View>
      </View>)}
      <Text style={styles.copy}>{t("Categories are shown by recorded spending. Essential input needs depend on crop conditions.",
        "వర్గాలు నమోదు చేసిన ఖర్చుల ప్రకారం కనిపిస్తాయి. అవసరమైన ఇన్‌పుట్లు పంట పరిస్థితిపై ఆధారపడతాయి.")}</Text>
      <Action label={t("Explain and speak summary", "బడ్జెట్ వివరించి వినిపించండి")} secondary disabled={busy} onPress={() => void perform(async () => {
        const response = await api.request<AssistantAnswer>(path + "/summary?language=" + language + "-IN", { method: "POST" }, undefined, 60000);
        player.pause(); remove(audio.current); audio.current = undefined; setAnswer(response);
        if (response.audio_base64) {
          const file = new File(Paths.cache, "budget-" + randomUUID() + ".wav");
          file.create(); file.write(response.audio_base64, { encoding: "base64" });
          audio.current = file;
          await setAudioModeAsync({ playsInSilentMode: true, allowsRecording: false });
          player.replace({ uri: file.uri }); player.play();
        }
      })} />
      {answer && <Text accessibilityLiveRegion="polite" style={styles.copy}>{answer.reply}</Text>}
      {answer?.audio_base64 && <Action label={status.playing ? t("Pause", "ఆపండి") : t("Replay summary", "సారాంశం మళ్లీ వినండి")} secondary onPress={() => {
        if (status.playing) player.pause();
        else void player.seekTo(0).then(() => player.play());
      }} />}
    </>}
    {!!error && <Text accessibilityRole="alert" style={styles.error}>{error}</Text>}
    {(busy || !!season && !report && !error) && <ActivityIndicator color={forest} />}
  </Card>;
}

export function MobileReceipts({ api, seasons, t, refresh }: { api: Api; seasons: Season[]; t: Translate; refresh: () => Promise<void> }) {
  const [id, setId] = useState("");
  const [scan, setScan] = useState<Scan>();
  const [draft, setDraft] = useState<Draft>();
  const [attempt, setAttempt] = useState(0);
  const [season, setSeason] = useState<number>();
  const [en, setEn] = useState(false);
  const [included, setIncluded] = useState(false);
  const [list, setList] = useState<ScanList>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [original, setOriginal] = useState("");
  const originalFile = useRef<File>(undefined);
  const math = draft && receiptMath(draft, included);
  const uncertain = scan?.state === "review" ? scan.uncertain : [];
  const label = (key: string, en: string, te: string) => t(en, te) + (uncertain.includes(key) ? t(" · Check", " · తనిఖీ") : "");

  useEffect(() => { void api.request<ScanList>(scanPath).then(setList).catch((e: Error) => setError(e.message)); }, [api]);
  useEffect(() => () => remove(originalFile.current), []);
  useEffect(() => {
    if (!id) return;
    const controller = new AbortController();
    void watchScan(api, id, controller.signal).then((result) => {
      if (result) { setScan(result); if (result.state === "review") setDraft(result.draft); }
    }).catch((failure: Error) => { if (!controller.signal.aborted) setError(failure.message); });
    return () => controller.abort();
  }, [api, id, attempt]);

  function open(next: string) {
    setError(""); setScan({ state: "scanning" }); setDraft(undefined); setIncluded(false); setOriginal("");
    remove(originalFile.current); originalFile.current = undefined; setId(next); setAttempt((n) => n + 1);
  }

  async function perform(task: () => Promise<void>) {
    setBusy(true); setError("");
    try { await task(); } catch (error) { setError((error as Error).message); }
    finally { setBusy(false); }
  }

  function photograph() {
    void perform(async () => {
      const permission = await ImagePicker.requestCameraPermissionsAsync();
      if (!permission.granted) throw new Error(t("Allow camera access in phone settings to photograph a bill.", "బిల్లు ఫోటో కోసం ఫోన్ సెట్టింగుల్లో కెమెరా అనుమతి ఇవ్వండి."));
      const photo = await ImagePicker.launchCameraAsync({ mediaTypes: ["images"], quality: 0.8, base64: true });
      if (photo.canceled) return;
      const asset = photo.assets[0];
      const upload = new File(Paths.cache, "receipt-upload-" + randomUUID() + ".jpg");
      const form = new FormData();
      try {
        if (!asset.base64) throw new Error(t("The camera did not return a usable photo.", "కెమెరా స్పష్టమైన ఫోటో ఇవ్వలేదు."));
        upload.create(); upload.write(asset.base64, { encoding: "base64" });
        form.append("file", { uri: upload.uri, name: "receipt.jpg", type: "image/jpeg" } as unknown as Blob);
        form.append("language", en ? "en-IN" : "te-IN");
        const result = await api.request<{ id: string }>(scanPath, { method: "POST", body: form }, undefined, 35000);
        open(result.id); setList(await api.request<ScanList>(scanPath));
      } finally { remove(upload); remove(new File(asset.uri)); }
    });
  }

  function updateItem(index: number, patch: Partial<ScanItem>) {
    setDraft((old) => old && ({ ...old, items: old.items.map((row, i) => i === index ? { ...row, ...patch } : row) }));
  }

  return <Card title={t("Scan farm receipts", "పొలం రసీదులు స్కాన్ చేయండి")}>
    <View style={styles.row}>
      <Action label="తెలుగు" secondary={en} onPress={() => setEn(false)} disabled={busy} />
      <Action label="English" secondary={!en} onPress={() => setEn(true)} disabled={busy} />
    </View>
    <Action label={t("Photograph a bill", "బిల్లు ఫోటో తీయండి")} onPress={photograph} disabled={busy} />
    {scan?.state === "scanning" && <>
      <Text accessibilityLiveRegion="polite" style={styles.copy}>{t("Waiting for Document AI.", "డాక్యుమెంట్ AI కోసం వేచి ఉంది.")}</Text>
      <Action label={t("Check status", "స్థితి చూడండి")} secondary onPress={() => setAttempt((n) => n + 1)} />
    </>}
    {!!id && <Action label={t("View original photo", "అసలు ఫోటో చూడండి")} secondary disabled={busy} onPress={() => void perform(async () => {
      const response = await api.fetchRaw(scanPath + "/" + id + "/attachment");
      if (!response.ok) throw new Error(t("Could not load the original.", "అసలు బిల్లు లోడ్ కాలేదు."));
      const mime = response.headers.get("Content-Type");
      if (mime !== "image/png" && mime !== "image/jpeg") throw new Error(t("Open the original PDF in the web receipt history.", "అసలు PDF కోసం వెబ్ రసీదు చరిత్ర తెరవండి."));
      const file = new File(Paths.cache, "receipt-" + randomUUID() + (mime === "image/png" ? ".png" : ".jpg"));
      file.create(); file.write(new Uint8Array(await response.arrayBuffer()));
      remove(originalFile.current); originalFile.current = file; setOriginal(file.uri);
    })} />}
    {!!original && <Image accessible accessibilityLabel={t("Original receipt photo", "అసలు రసీదు ఫోటో")} source={{ uri: original }} style={{ width: "100%", height: 300 }} resizeMode="contain" />}
    {scan?.state === "review" && draft && math && <>
      {scan.unreadable && <Text style={styles.error}>{t("The scan may be incomplete. Check each line against the original.", "స్కాన్ అసంపూర్ణంగా ఉండవచ్చు. ప్రతి వరుసను అసలు బిల్లుతో పోల్చండి.")}</Text>}
      <Text style={styles.label}>{t("Crop season", "పంట సీజన్")}</Text>
      <View style={styles.row}>{seasons.map((row) => <Action key={row.id} label={row.crop + " · " + row.name} secondary={season !== row.id}
        disabled={busy} onPress={() => setSeason(row.id)} />)}</View>
      {headerFields.map(([key, enLabel, teLabel]) => <View key={key} style={uncertain.includes(key) && { backgroundColor: "#fff2d6" }}>
        <Field label={label(key, enLabel, teLabel)} value={draft[key]} editable={!busy} onChangeText={(value) => setDraft({ ...draft, [key]: value })} />
      </View>)}
      {draft.items.map((item, index) => <View key={index} style={styles.expense}>
        <Text style={styles.label}>{t("Item", "వస్తువు")} {index + 1}</Text>
        {itemFields.map(([key, enLabel, teLabel]) => {
          const path = "items." + index + "." + key;
          return <View key={key} style={uncertain.includes(path) && { backgroundColor: "#fff2d6" }}>
            <Field label={label(path, enLabel, teLabel)} value={item[key]} editable={!busy} onChangeText={(value) => updateItem(index, { [key]: value })} />
          </View>;
        })}
        <View style={styles.row}>{categories.map((key) => <Action key={key} label={t(...categoryNames[key])}
          secondary={item.category !== key} disabled={busy} onPress={() => updateItem(index, { category: key })} />)}</View>
        <Action label={t("Remove line", "వరుస తొలగించండి")} secondary disabled={busy} onPress={() => setDraft({ ...draft, items: draft.items.filter((_, i) => i !== index) })} />
      </View>)}
      <Action label={t("Add line", "వరుస జోడించండి")} secondary disabled={busy || draft.items.length >= 50} onPress={() => setDraft({ ...draft, items: [...draft.items, { ...blankItem }] })} />
      <Action label={included ? t("Tax and discounts included in lines", "వరుసల్లోనే పన్ను, తగ్గింపు ఉన్నాయి") : t("Apply tax and discounts to subtotal", "ఉపమొత్తానికి పన్ను, తగ్గింపు కలపండి")}
        secondary disabled={busy} onPress={() => setIncluded(!included)} />
      <Text style={styles.label}>{t("Calculated", "లెక్కించినది")} {formatPaise(math.expected)} · {t("Bill", "బిల్లు")} {formatPaise(math.billed)}</Text>
      <Text style={styles.copy}>{t("Confirm only when the totals match, the bill is in INR, and the expenses are new.",
        "మొత్తాలు సరిపోలితే, బిల్లు రూపాయల్లో ఉంటే, ఖర్చులు కొత్తవైతే నిర్ధారించండి.")}</Text>
      <Action label={t("Confirm and save expenses", "నిర్ధారించి ఖర్చులు సేవ్ చేయండి")} disabled={busy || !math.ready || !season} onPress={() => {
        if (!season) return;
        void perform(async () => {
          await api.request(scanPath + "/" + id + "/confirm", jsonRequest("POST", receiptBody(draft, season, included)));
          open(id); setList(await api.request<ScanList>(scanPath)); await refresh();
        });
      }} />
    </>}
    {!!id && scan?.state !== "confirmed" && <Action label={t("Discard draft", "ముసాయిదా తొలగించండి")} secondary disabled={busy}
      onPress={() => void perform(async () => {
        await api.request(scanPath + "/" + id, { method: "DELETE" }); setId(""); setScan(undefined); setDraft(undefined); setOriginal("");
        remove(originalFile.current); originalFile.current = undefined; setList(await api.request<ScanList>(scanPath));
      })} />}
    {scan?.state === "confirmed" && <Text accessibilityLiveRegion="polite" style={styles.copy}>{t("Receipt saved to expenses.", "రసీదు ఖర్చుల్లో సేవ్ అయ్యింది.")} · {formatPaise(scan.saved.total_paise)}</Text>}
    {!!error && <Text accessibilityRole="alert" style={styles.error}>{error}</Text>}
    {(busy || !list && !error) && <ActivityIndicator color={forest} />}
    <Text accessibilityRole="header" style={styles.label}>{t("Receipt history", "రసీదుల చరిత్ర")}</Text>
    {list?.map((row) => <Action key={row.id} secondary disabled={busy} onPress={() => open(row.id)}
      label={row.saved ? row.saved.receipt.shop + " · " + row.saved.receipt.purchase_date + " · " + formatPaise(row.saved.total_paise)
        : t("Resume scan", "స్కాన్ కొనసాగించండి") + " · " + row.id.slice(0, 6)} />)}
  </Card>;
}
