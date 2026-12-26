import { useEffect, useRef, useState } from "react";
import { ActivityIndicator, Linking, Text, View } from "react-native";
import { AudioModule, RecordingPresets, setAudioModeAsync, useAudioPlayer, useAudioPlayerStatus, useAudioRecorder } from "expo-audio";
import { randomUUID } from "expo-crypto";
import { File, Paths } from "expo-file-system";
import { API_VERSION, ApiError, jsonRequest, type createApi } from "../shared/api";
import { draftExpenses, proposalDetails, type AssistantAnswer, type Decision, type Preview, type ReplyLanguage } from "../shared/assistant";
import { bilingualExpense, exactPaise } from "../shared/expense-notebook";
import { formatPaise, type ExpenseInput, type Language, type Season } from "../shared/farm";
import { MobileFinanceResult } from "./finance";
import { ExpenseFields } from "./notebook";
import { Action, Card, Field, forest, styles } from "./ui";

type Phase = "idle" | "permission" | "recording" | "processing";
type Request = { step: "turn" | "voice"; options: RequestInit; recording?: string };

function removeFile(uri?: string) {
  if (!uri) return;
  try {
    const file = new File(uri);
    if (file.exists) file.delete();
  } catch { /* The OS can clear the temporary cache. */ }
}

export function MobileAssistant({ api, language, seasons, refresh }: {
  api: ReturnType<typeof createApi>; language: Language; seasons: Season[]; refresh: () => Promise<void>;
}) {
  const t = (en: string, te: string) => language === "en" ? en : te;
  const [phase, setPhase] = useState<Phase>("idle");
  const [error, setError] = useState("");
  const [settings, setSettings] = useState(false);
  const [typed, setTyped] = useState("");
  const [narrate, setNarrate] = useState(true);
  const [preferred, setPreferred] = useState<ReplyLanguage | "">("");
  const [history, setHistory] = useState<AssistantAnswer[]>([]);
  const [preview, setPreview] = useState<Preview>();
  const [items, setItems] = useState<ExpenseInput[]>([]);
  const [readyAudio, setReadyAudio] = useState(false);
  const [retryUntil, setRetryUntil] = useState(0);
  const recorder = useAudioRecorder(RecordingPresets.HIGH_QUALITY);
  const player = useAudioPlayer();
  const audio = useAudioPlayerStatus(player);
  const timeout = useRef<ReturnType<typeof setTimeout> | null>(null);
  const draftRequest = useRef<Request | null>(null);
  const context = useRef<string[]>([]);
  const audioFile = useRef<string>(undefined);
  const active = useRef<AbortController | null>(null);
  const mounted = useRef(true);
  const stopping = useRef(false);
  const latest = history.at(-1);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      if (timeout.current) clearTimeout(timeout.current);
      active.current?.abort();
      removeFile(draftRequest.current?.recording);
      removeFile(audioFile.current);
    };
  }, []);

  useEffect(() => {
    if (!retryUntil) return;
    const timer = setTimeout(() => setRetryUntil(0), Math.max(0, retryUntil - Date.now()));
    return () => clearTimeout(timer);
  }, [retryUntil]);

  function show(answer: AssistantAnswer) {
    setHistory((current) => [...current, { ...answer, audio_base64: null }].slice(-6));
    setPreview(answer.action ?? undefined);
    setItems(answer.action ? draftExpenses(answer.action.proposal) : []);
    player.pause();
    const previous = audioFile.current;
    audioFile.current = undefined;
    setReadyAudio(false);
    if (answer.audio_base64) {
      const file = new File(Paths.cache, "raithuvoice-" + randomUUID() + ".wav");
      try {
        file.create();
        file.write(answer.audio_base64, { encoding: "base64" });
        player.replace({ uri: file.uri });
        audioFile.current = file.uri;
        setReadyAudio(true);
        if (answer.kind === "confirmed") player.play();
      } catch {
        removeFile(file.uri);
        setError(t("Audio could not be played. The reply is shown below.", "ఆడియో వినిపించలేదు. సమాధానం కింద ఉంది."));
      }
    }
    removeFile(previous);
  }

  async function run(path: string, options: RequestInit, maximum: number) {
    if (active.current || retryUntil) return;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), maximum);
    active.current = controller;
    setPhase("processing");
    setError("");
    try {
      return await api.request<AssistantAnswer>("/farm/assistant/" + path,
        { ...options, signal: controller.signal }, API_VERSION);
    } catch (failure) {
      if (!mounted.current) return;
      if (failure instanceof ApiError && failure.status === 429) {
        const seconds = Math.max(1, failure.retryAfter || 5);
        setRetryUntil(Date.now() + seconds * 1000);
        setError(t("Sarvam is busy. Retry in about " + seconds + " seconds.", "సర్వం బిజీగా ఉంది. " + seconds + " సెకన్ల తర్వాత ప్రయత్నించండి."));
      } else if (controller.signal.aborted || (failure instanceof ApiError && failure.status === 504)) {
        setError(t("The request timed out. You can retry it.", "సమయం ముగిసింది. మళ్లీ ప్రయత్నించండి."));
      } else {
        setError(failure instanceof Error ? failure.message : t("Request failed.", "అభ్యర్థన విఫలమైంది."));
      }
    } finally {
      clearTimeout(timer);
      active.current = null;
      if (mounted.current) setPhase("idle");
    }
  }

  async function send(request: Request) {
    if (active.current || retryUntil) return;
    if (draftRequest.current !== request) removeFile(draftRequest.current?.recording);
    draftRequest.current = request;
    const answer = await run(request.step, request.options, 110_000);
    if (!answer || !mounted.current) return;
    removeFile(request.recording);
    draftRequest.current = null;
    if (request.step === "turn") setTyped("");
    context.current = ["clarify", "advice"].includes(answer.kind) && answer.transcript
      ? [...context.current, answer.transcript].slice(-3) : [];
    show(answer);
  }

  function sendText() {
    const message = typed.trim();
    if (!message) return;
    void send({ step: "turn", options: jsonRequest("POST", { message, context: context.current,
      request_id: randomUUID(), narrate, reply_language: preferred || (/[ఀ-౿]/.test(message) ? "te-IN" : "en-IN") }) });
  }

  async function stop() {
    if (stopping.current) return;
    stopping.current = true;
    if (timeout.current) clearTimeout(timeout.current);
    setPhase("processing");
    try {
      await recorder.stop();
      await setAudioModeAsync({ allowsRecording: false, playsInSilentMode: true });
      const uri = recorder.uri;
      if (!uri || !mounted.current) { removeFile(uri ?? undefined); return; }
      const form = new FormData();
      form.append("file", { uri, name: "recording.m4a", type: "audio/mp4" } as unknown as Blob);
      form.append("request_id", randomUUID());
      form.append("context", JSON.stringify(context.current));
      form.append("narrate", String(narrate));
      if (preferred) form.append("reply_language", preferred);
      await send({ step: "voice", options: { method: "POST", body: form }, recording: uri });
    } catch {
      removeFile(recorder.uri ?? undefined);
      if (mounted.current) setError(t("Could not finish recording.", "రికార్డింగ్ పూర్తి కాలేదు."));
    } finally {
      stopping.current = false;
      if (mounted.current) setPhase("idle");
    }
  }

  async function start() {
    setPhase("permission");
    setError("");
    setSettings(false);
    player.pause();
    try {
      const permission = await AudioModule.requestRecordingPermissionsAsync();
      if (!mounted.current) return;
      if (!permission.granted) {
        setSettings(!permission.canAskAgain);
        setError(t("Allow microphone access or type your request below.", "మైక్రోఫోన్‌కు అనుమతి ఇవ్వండి లేదా అభ్యర్థన టైప్ చేయండి."));
        setPhase("idle");
        return;
      }
      await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
      await recorder.prepareToRecordAsync();
      if (!mounted.current) return;
      recorder.record();
      setPhase("recording");
      timeout.current = setTimeout(() => void stop(), 29_000);
    } catch {
      if (mounted.current) {
        setPhase("idle");
        setError(t("The microphone could not start. You can type instead.", "మైక్రోఫోన్ పని చేయలేదు. టైప్ చేయవచ్చు."));
      }
    }
  }

  async function decide(decision: Decision) {
    if (!preview || !latest) return;
    if (decision === "confirm" && items.some((item) => !item.description.trim() || !exactPaise(item.amount_rupees))) {
      setError(t("Every expense needs a description and positive amount.", "ప్రతి ఖర్చుకు వివరణ, సరైన మొత్తం అవసరం."));
      return;
    }
    const answer = await run("actions/" + preview.id + "/decision", jsonRequest("POST", {
      decision, reply_language: preferred || latest.reply_language,
      expenses: decision === "confirm" && items.length ? items.map(bilingualExpense) : undefined,
    }), 35_000);
    if (!answer || !mounted.current) return;
    show(answer);
    if (answer.kind === "confirmed") void refresh().catch(() => undefined);
  }

  const busy = phase !== "idle" || !!retryUntil;
  return <Card title={t("Voice assistant", "మాటల సహాయకుడు")}>
    <View style={styles.row}>{(["", "te-IN", "en-IN"] as const).map((value) => <Action key={value}
      label={value === "te-IN" ? "తెలుగు" : value === "en-IN" ? "English" : t("Auto reply language", "భాషను గుర్తించండి")}
      secondary={preferred !== value} disabled={phase !== "idle"} onPress={() => setPreferred(value)} />)}</View>
    <Action label={phase === "recording" ? t("Stop recording", "రికార్డింగ్ ఆపండి") : t("Start microphone", "మైక్రోఫోన్ ప్రారంభించండి")}
      onPress={() => phase === "recording" ? void stop() : void start()} disabled={phase !== "recording" && busy} />
    {phase !== "idle" && <Text accessibilityLiveRegion="polite" style={styles.label}>
      {phase === "recording" ? t("Recording · stops after 29 seconds", "రికార్డింగ్ · 29 సెకన్ల తర్వాత ఆగుతుంది")
        : phase === "permission" ? t("Checking microphone permission", "మైక్రోఫోన్ అనుమతి చూస్తున్నాం")
        : t("Processing…", "ప్రాసెస్ అవుతోంది…")}
    </Text>}
    {phase === "processing" && <ActivityIndicator color={forest} />}
    <Action label={narrate ? t("Spoken replies on", "వాయిస్ సమాధానాలు ఆన్") : t("Spoken replies off", "వాయిస్ సమాధానాలు ఆఫ్")}
      secondary onPress={() => setNarrate(!narrate)} disabled={phase !== "idle"} />
    <Field label={t("Type your request", "మీ అభ్యర్థన టైప్ చేయండి")} value={typed} onChangeText={setTyped} maxLength={1200} multiline editable={phase === "idle"} />
    <Action label={t("Send text", "టెక్స్ట్ పంపండి")} onPress={sendText} disabled={busy || !typed.trim()} />
    {!!error && <Text accessibilityRole="alert" style={styles.error}>{error}</Text>}
    {settings && <Action label={t("Open phone settings", "ఫోన్ సెట్టింగులు తెరవండి")} secondary onPress={() => void Linking.openSettings().catch(() => undefined)} />}
    {!!draftRequest.current && <Action label={t("Retry same request", "అదే అభ్యర్థన మళ్లీ ప్రయత్నించండి")} secondary disabled={busy}
      onPress={() => { if (draftRequest.current) void send(draftRequest.current); }} />}
    {history.map((answer, index) => <View key={index} style={styles.expense}>
      {answer.transcript && <Text style={styles.label}>{answer.transcript}</Text>}
      <Text style={styles.copy}>{answer.reply}</Text>
      {answer.financial && <MobileFinanceResult result={answer.financial} t={t} />}
      {answer.sources?.map((source) => <Text key={source.id} accessibilityRole="link" style={styles.label}
        onPress={() => void Linking.openURL(source.url).catch(() => undefined)}>{source.institution} · {source.title}</Text>)}
    </View>)}
    {readyAudio && <View style={styles.row}>
      <Action label={audio.playing ? t("Pause reply", "సమాధానం ఆపండి") : t("Play reply", "సమాధానం వినండి")}
        onPress={() => audio.playing ? player.pause() : player.play()} disabled={phase !== "idle"} secondary />
      <Action label={t("Replay", "మళ్లీ వినండి")} onPress={() => void player.seekTo(0).then(() => player.play())}
        disabled={phase !== "idle"} secondary />
      {audio.playing && <Text accessibilityLiveRegion="polite" style={styles.label}>{t("Speaking", "మాట్లాడుతోంది")}</Text>}
    </View>}
    {latest?.audio_unavailable && <Text style={styles.copy}>{t("Spoken reply unavailable.", "ఆడియో అందుబాటులో లేదు.")}</Text>}
    {preview && <Card title={t("Review before saving", "సేవ్ చేసే ముందు పరిశీలించండి")}>
      {proposalDetails(preview.proposal, t).map(([label, value]) => <Text key={label} style={styles.label}>{label} · {value}</Text>)}
      {items.map((item, index) => <View key={index} style={styles.expense}>
        <Text style={styles.label}>{t("Expense", "ఖర్చు")} {index + 1}</Text>
        <ExpenseFields item={item} onChange={(change) => setItems((current) => current.map((row, i) => i === index ? { ...row, ...change } : row))}
          seasons={seasons} mode={language} t={t} disabled={busy} />
      </View>)}
      {items.length > 0 && <Text style={styles.total}>{t("Total", "మొత్తం")} · {formatPaise(items.reduce((sum, item) => sum + exactPaise(item.amount_rupees), 0))}</Text>}
      <Action label={t("Confirm and save", "నిర్ధారించి సేవ్ చేయండి")} onPress={() => void decide("confirm")} disabled={busy} />
      <Action label={t("Cancel action", "పనిని రద్దు చేయండి")} secondary onPress={() => void decide("cancel")} disabled={busy} />
    </Card>}
  </Card>;
}
