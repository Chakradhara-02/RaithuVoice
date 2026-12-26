import { useCallback, useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator, AppState, ScrollView, Text, View,
} from "react-native";
import { SafeAreaProvider, SafeAreaView } from "react-native-safe-area-context";
import { StatusBar } from "expo-status-bar";
import * as SecureStore from "expo-secure-store";
import { ApiError, createApi } from "../shared/api";
import { formatPaise, pairingCodePattern } from "../shared/farm";
import type { Language, WorkspaceData } from "../shared/farm";

import { Action, Card, Field, forest, styles } from "./ui";
import { MobileCropAssessment } from "./crop-assessment";
import { MobileBudget, MobileReceipts } from "./bookkeeping";
import { MobileNotebook } from "./notebook";
import { MobileActual, MobileSales } from "./finance";
import { MobileAssistant } from "./assistant";

const configuredOrigin = process.env.EXPO_PUBLIC_RAITHUVOICE_API_URL?.trim() ?? "";
const originKey = "raithuvoice.mobile.server";

function validOrigin(input: string): string {
  try {
    const url = new URL(input.trim());
    const secure = url.protocol === "https:" || (__DEV__ && url.protocol === "http:");
    return secure && !url.username && !url.password && url.pathname === "/" && !url.search && !url.hash
      ? url.origin : "";
  } catch {
    return "";
  }
}
const tokenKey = "raithuvoice.mobile.session";
function FarmApp() {
  const [apiOrigin, setApiOrigin] = useState(validOrigin(configuredOrigin));
  const [server, setServer] = useState("");
  const [token, setToken] = useState<string>();
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [code, setCode] = useState("");
  const [language, setLanguage] = useState<Language>("te");
  const [data, setData] = useState<WorkspaceData | null>(null);
  const [page, setPage] = useState<"notebook" | "voice" | "sales" | "profit" | "budget" | "receipts" | "crop-assessment">("notebook");
  const api = useMemo(() => createApi(apiOrigin, token), [token]);
  const t = (en: string, te: string) => language === "en" ? en : te;

  const configOK = Boolean(apiOrigin);

  useEffect(() => {
    let active = true;
    Promise.all([SecureStore.getItemAsync(originKey), SecureStore.getItemAsync(tokenKey)])
      .then(([savedOrigin, stored]) => {
        if (!active) return;
        const origin = validOrigin(configuredOrigin || savedOrigin || "");
        setApiOrigin(origin);
        if (!origin || !stored) return;
        const session = JSON.parse(stored);
        if (session.origin === origin && typeof session.token === "string") setToken(session.token);
      })
      .catch(() => { if (active) setError("Could not open secure device storage."); })
      .finally(() => { if (active) setReady(true); });
    return () => { active = false; };
  }, []);

  const refresh = useCallback(async () => {
    if (!token || !configOK) return;
    const [workspace, preference] = await Promise.all([api.workspace(), api.language()]);
    setData(workspace);
    setLanguage(preference.language);
  }, [api, configOK, token]);

  useEffect(() => {
    let active = true;
    if (token) void refresh().catch(async (failure: unknown) => {
      if (!active) return;
      if (failure instanceof ApiError && failure.status === 401) {
        await SecureStore.deleteItemAsync(tokenKey).catch(() => undefined);
        if (!active) return;
        setData(null);
        setToken(undefined);
      }
      setError(failure instanceof Error ? failure.message : "Could not load the farm.");
    });
    return () => { active = false; };
  }, [refresh, token]);

  useEffect(() => {
    const subscription = AppState.addEventListener("change", (state) => {
      if (state === "active" && token) void refresh().catch(() => undefined);
    });
    return () => subscription.remove();
  }, [refresh, token]);

  async function perform(task: () => Promise<void>) {
    setBusy(true);
    setError("");
    try { await task(); }
    catch (failure) { setError(failure instanceof Error ? failure.message : "The request failed. Try again."); }
    finally { setBusy(false); }
  }

  function saveServer() {
    const origin = validOrigin(server);
    if (!origin) {
      setError(t("Enter the HTTPS address of your RaithuVoice website.", "రైతువాయిస్ వెబ్‌సైట్ HTTPS చిరునామాను నమోదు చేయండి."));
      return;
    }
    void perform(async () => {
      const health = await createApi(origin).request<{ status: string }>("/readiness");
      if (health?.status !== "ready") throw new Error(t("RaithuVoice is not ready at that address.", "ఆ చిరునామాలో రైతువాయిస్ సిద్ధంగా లేదు."));
      await SecureStore.setItemAsync(originKey, origin);
      setCode("");
      setApiOrigin(origin);
    });
  }

  function link() {
    const entered = code.trim();
    if (!pairingCodePattern.test(entered)) {
      setError(t("Enter the full pairing code from the web app.", "వెబ్ యాప్ నుంచి పూర్తి కోడ్‌ను నమోదు చేయండి."));
      return;
    }
    void perform(async () => {
      const session = await api.exchange(entered);
      try {
        await SecureStore.setItemAsync(tokenKey, JSON.stringify({ origin: apiOrigin, token: session.access_token }));
      } catch (failure) {
        await createApi(apiOrigin, session.access_token).unlink().catch(() => undefined);
        throw failure;
      }
      setCode("");
      setToken(session.access_token);
    });
  }

  function unlink() {
    void perform(async () => {
      try { await api.unlink(); }
      catch (failure) { if (!(failure instanceof ApiError && failure.status === 401)) throw failure; }
      await SecureStore.deleteItemAsync(tokenKey);
      setData(null);
      setToken(undefined);
    });
  }

  return <SafeAreaView style={styles.safe}>
    <StatusBar style="dark" />
    <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
      <View style={styles.header}>
        <Text style={styles.kicker}>{t("FARM WORKSPACE", "పొలం వివరాలు")}</Text>
        <Text accessibilityRole="header" style={styles.title}>RaithuVoice</Text>
        <Text style={styles.intro}>{t("Your farm records on web and mobile.", "వెబ్, మొబైల్‌లో మీ పొలం లెక్కలు.")}</Text>
      </View>
      <View style={styles.row}>{(["te", "en"] as const).map((lang) =>
        <Action key={lang} label={lang === "te" ? "తెలుగు" : "English"} secondary={language !== lang} disabled={busy}
          onPress={() => token ? void perform(async () => { await api.saveLanguage(lang); setLanguage(lang); }) : setLanguage(lang)} />
      )}</View>
      {!!error && <Text accessibilityRole="alert" style={styles.error}>{error}</Text>}
      {!ready ? <ActivityIndicator color={forest} /> : !configOK ? <Card title={t("API configuration required", "ఏపీఐ చిరునామా అవసరం")}>
        <Field label={t("RaithuVoice website HTTPS address", "రైతువాయిస్ వెబ్‌సైట్ HTTPS చిరునామా")}
          value={server} onChangeText={setServer} keyboardType="url" autoCapitalize="none" autoCorrect={false} />
        <Action label={t("Connect to server", "సర్వర్‌కు కనెక్ట్ చేయండి")} onPress={saveServer} disabled={busy || !server.trim()} />
      </Card> : !token ? <Card title={t("Link your farm", "మీ పొలాన్ని అనుసంధానించండి")}>
        <Text style={styles.copy}>{t("Generate a pairing code on the web Farm Profile page and paste it here.", "వెబ్‌లో పొలం వివరాల పేజీ నుంచి కోడ్ తీసుకుని ఇక్కడ నమోదు చేయండి.")}</Text>
        <Field label={t("Pairing code", "అనుసంధాన కోడ్")} value={code} onChangeText={setCode}
          autoCapitalize="none" autoCorrect={false} secureTextEntry />
        <Text style={styles.copy}>{apiOrigin}</Text>
        <Action label={t("Link device", "ఫోన్‌ను అనుసంధానించండి")} onPress={link} disabled={busy || !code.trim()} />
        {!configuredOrigin && <Action label={t("Change server", "సర్వర్ మార్చండి")} secondary disabled={busy}
          onPress={() => void perform(async () => {
            await SecureStore.deleteItemAsync(originKey);
            setCode("");
            setApiOrigin("");
          })} />}
      </Card> : <>
        {data ? <>
          <Card title={data.profile?.name || t("My farm", "నా పొలం")}>
            {data.profile && <Text style={styles.copy}>{data.profile.district} · {data.profile.area_acres} {t("acres", "ఎకరాలు")} · {data.profile.crops.join(", ")}</Text>}
            <Text style={styles.label}>{t("Total recorded expenses", "నమోదైన మొత్తం ఖర్చు")}</Text>
            <Text style={styles.total}>{formatPaise(data.summary.total_paise)}</Text>
            <Action label={t("Refresh", "తాజా వివరాలు చూడండి")} onPress={() => void perform(refresh)} disabled={busy} secondary />
          </Card>
          <View style={styles.row}>
            <Action label={t("Expense notebook", "ఖర్చుల పుస్తకం")} secondary={page !== "notebook"} onPress={() => setPage("notebook")} />
            <Action label={t("Voice assistant", "మాటల సహాయకుడు")} secondary={page !== "voice"} onPress={() => setPage("voice")} />
            <Action label={t("Income and sales", "ఆదాయం, అమ్మకాలు")} secondary={page !== "sales"} onPress={() => setPage("sales")} />
            <Action label={t("Profit and loss", "లాభనష్టాలు")} secondary={page !== "profit"} onPress={() => setPage("profit")} />
            <Action label={t("Budgets", "బడ్జెట్లు")} secondary={page !== "budget"} onPress={() => setPage("budget")} />
            <Action label={t("Crop symptoms", "పంట లక్షణాలు")} secondary={page !== "crop-assessment"} onPress={() => setPage("crop-assessment")} />
            <Action label={t("Scan receipts", "రసీదులు స్కాన్")} secondary={page !== "receipts"} onPress={() => setPage("receipts")} />
          </View>
          <View style={page !== "notebook" && { display: "none" }}>
            <MobileNotebook data={data} api={api} refresh={refresh} language={language} openVoice={() => setPage("voice")} />
          </View>
          {page === "sales" && <MobileSales api={api} t={t} seasons={data.seasons} openVoice={() => setPage("voice")} />}
          {page === "profit" && <MobileActual api={api} t={t} />}
          {page === "budget" && <MobileBudget api={api} seasons={data.seasons} language={language} t={t} openVoice={() => setPage("voice")} />}
          {page === "receipts" && <MobileReceipts api={api} seasons={data.seasons} t={t} refresh={refresh} />}
          {page === "crop-assessment" && <MobileCropAssessment api={api} language={language} t={t} />}
          {page === "voice" && <MobileAssistant api={api} language={language} seasons={data.seasons} refresh={refresh} />}
        </> : error ? <Action label={t("Retry", "మళ్లీ ప్రయత్నించండి")} onPress={() => void perform(refresh)} disabled={busy} /> : <ActivityIndicator color={forest} />}
        <Action label={t("Unlink this phone", "ఈ ఫోన్‌ను తీసివేయండి")} onPress={unlink} disabled={busy} secondary />
      </>}
      {busy && <ActivityIndicator color={forest} accessibilityLabel={t("Processing", "ప్రాసెస్ అవుతోంది")} />}
    </ScrollView>
  </SafeAreaView>;
}

export default function App() {
  return <SafeAreaProvider><FarmApp /></SafeAreaProvider>;
}
