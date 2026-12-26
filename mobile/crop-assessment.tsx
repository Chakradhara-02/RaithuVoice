import { useEffect, useRef, useState } from "react";
import { ActivityIndicator, Image, Linking, Switch, Text, View } from "react-native";
import { AudioModule, RecordingPresets, setAudioModeAsync, useAudioPlayer, useAudioPlayerStatus, useAudioRecorder } from "expo-audio";
import { File, Paths } from "expo-file-system";
import { randomUUID } from "expo-crypto";
import * as ImagePicker from "expo-image-picker";
import type { createApi } from "../shared/api";
import {
  assessmentDetails, assessmentFields, assessmentOptions, assessmentPath, assessmentReady,
  emptyAssessment, mediaLimit, privacyCopy, recordingSeconds,
} from "../shared/crop-assessment";
import type { AssessmentResult } from "../shared/crop-assessment";
import { Action, Card, Field, forest, styles } from "./ui";

function remove(uri?: string) {
  if (!uri) return;
  try {
    const file = new File(uri);
    if (file.exists) file.delete();
  } catch { /* The system can reclaim its private cache. */ }
}

export function MobileCropAssessment({ api, language, t }: {
  api: ReturnType<typeof createApi>; language: "te" | "en"; t: (en: string, te: string) => string;
}) {
  const [draft, setDraft] = useState(emptyAssessment);
  const [expanded, setExpanded] = useState<keyof typeof assessmentOptions>();
  const [image, setImage] = useState("");
  const [audio, setAudio] = useState("");
  const [consent, setConsent] = useState(false);
  const [status, setStatus] = useState<"idle" | "camera" | "starting" | "recording" | "finishing" | "sending">("idle");
  const [answer, setAnswer] = useState<AssessmentResult>();
  const [error, setError] = useState("");
  const recorder = useAudioRecorder(RecordingPresets.HIGH_QUALITY);
  const player = useAudioPlayer();
  const playback = useAudioPlayerStatus(player);
  const live = useRef(true);
  const recording = useRef(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const request = useRef<AbortController | null>(null);
  const attachments = useRef({ image: "", audio: "" });

  useEffect(() => {
    live.current = true;
    return () => {
      live.current = false;
      if (timer.current) clearTimeout(timer.current);
      request.current?.abort();
      if (recording.current) void recorder.stop().then(() => remove(recorder.uri ?? "")).catch(() => undefined);
      remove(attachments.current.image);
      remove(attachments.current.audio);
    };
  }, [recorder]);

  function setPhoto(uri: string) {
    remove(attachments.current.image);
    attachments.current.image = uri;
    setImage(uri);
  }

  function setRecording(uri: string) {
    player.pause();
    remove(attachments.current.audio);
    attachments.current.audio = uri;
    if (uri) player.replace({ uri });
    setAudio(uri);
  }

  async function takePhoto() {
    setStatus("camera"); setError("");
    try {
      const permission = await ImagePicker.requestCameraPermissionsAsync();
      if (!live.current) return;
      if (!permission.granted) throw new Error(t("Enable camera permission in phone settings or describe the symptoms.", "ఫోన్ సెట్టింగుల్లో కెమెరా అనుమతి ఇవ్వండి లేదా లక్షణాలను వివరించండి."));
      const capture = await ImagePicker.launchCameraAsync({ mediaTypes: ["images"], quality: 0.75, base64: true });
      if (capture.canceled) return;
      const asset = capture.assets[0];
      try {
        if (!live.current) return;
        if (!asset.base64) throw new Error(t("The camera did not return a usable photo.", "కెమెరా స్పష్టమైన ఫోటో ఇవ్వలేదు."));
        if (asset.base64.length > Math.ceil(mediaLimit * 4 / 3) + 4) {
          throw new Error(t("The selected photo is too large.", "ఫోటో పరిమాణం ఎక్కువగా ఉంది."));
        }
        const file = new File(Paths.cache, "crop-photo-" + randomUUID() + ".jpg");
        file.create();
        try {
          file.write(asset.base64, { encoding: "base64" });
          setPhoto(file.uri);
        } catch (failure) {
          remove(file.uri);
          throw failure;
        }
      } finally { remove(asset.uri); }
    } catch (failure) {
      if (live.current) setError((failure as Error).message);
    } finally { if (live.current) setStatus("idle"); }
  }

  async function stopRecording() {
    if (!recording.current) return;
    recording.current = false;
    if (timer.current) clearTimeout(timer.current);
    setStatus("finishing");
    try {
      await recorder.stop();
      const uri = recorder.uri;
      if (!live.current) { remove(uri ?? ""); return; }
      await setAudioModeAsync({ allowsRecording: false, playsInSilentMode: true });
      if (!live.current) { remove(uri ?? ""); return; }
      if (!uri) throw new Error(t("No recording was received.", "రికార్డింగ్ అందలేదు."));
      const size = new File(uri).size;
      if (!size || size > mediaLimit) {
        remove(uri);
        throw new Error(t("Record a shorter, non-empty description.", "చిన్న వివరణను మళ్లీ రికార్డ్ చేయండి."));
      }
      setRecording(uri);
    } catch (failure) {
      const uri = recorder.uri;
      if (uri && uri !== attachments.current.audio) remove(uri);
      if (live.current) setError((failure as Error).message);
    } finally { if (live.current) setStatus("idle"); }
  }

  async function record() {
    setStatus("starting"); setError(""); player.pause();
    try {
      const granted = await AudioModule.requestRecordingPermissionsAsync();
      if (!live.current) return;
      if (!granted.granted) throw new Error(t("Enable microphone permission or type your description.", "మైక్రోఫోన్ అనుమతి ఇవ్వండి లేదా వివరాలను టైప్ చేయండి."));
      await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
      await recorder.prepareToRecordAsync();
      if (!live.current) return;
      recorder.record();
      recording.current = true;
      setStatus("recording");
      timer.current = setTimeout(() => void stopRecording(), recordingSeconds * 1000);
    } catch (failure) {
      if (live.current) { setError((failure as Error).message); setStatus("idle"); }
    }
  }

  async function submit() {
    if (request.current || !assessmentReady(draft, !!image || !!audio, consent)) return;
    setStatus("sending"); setError(""); setAnswer(undefined);
    const controller = new AbortController();
    const deadline = setTimeout(() => controller.abort(), 65000);
    request.current = controller;
    try {
      const form = new FormData();
      form.append("details", assessmentDetails(draft, language, consent));
      if (image) form.append("image", { uri: image, name: "crop.jpg", type: "image/jpeg" } as unknown as Blob);
      if (audio) form.append("audio", { uri: audio, name: "symptoms.m4a", type: "audio/mp4" } as unknown as Blob);
      const result = await api.request<AssessmentResult>(assessmentPath, { method: "POST", body: form, signal: controller.signal });
      if (!live.current || controller.signal.aborted) return;
      setAnswer(result); setPhoto(""); setRecording(""); setConsent(false);
    } catch (failure) {
      if (live.current && !controller.signal.aborted) setError((failure as Error).message);
    } finally {
      clearTimeout(deadline);
      request.current = null;
      if (live.current) {
        if (controller.signal.aborted) setError(t("Processing stopped. You can retry or remove the files.", "పరిశీలన ఆగింది. మళ్లీ ప్రయత్నించండి లేదా ఫైళ్లను తొలగించండి."));
        setStatus("idle");
      }
    }
  }

  const busy = status !== "idle";
  return <Card title={t("Crop symptom assessment", "పంట లక్షణాల పరిశీలన")}>
    <Text style={styles.copy}>{t("If damage is spreading quickly, contact your local agricultural officer or KVK promptly.", "నష్టం వేగంగా వ్యాపిస్తే వెంటనే స్థానిక వ్యవసాయ అధికారి లేదా కేవీకేను సంప్రదించండి.")}</Text>
    {assessmentFields.map(([key, en, te]) => {
      const selected = assessmentOptions[key].find(([value]) => value === draft[key]);
      return <View key={key} style={styles.expense}>
        <Action secondary disabled={busy} label={t(en, te) + " · " + (selected ? t(selected[1], selected[2]) : t("Choose", "ఎంచుకోండి"))}
          onPress={() => setExpanded(expanded === key ? undefined : key)} />
        {expanded === key && <View style={styles.row}>{assessmentOptions[key].map(([value, english, telugu]) =>
          <Action key={value} label={t(english, telugu)} secondary={value !== draft[key]} disabled={busy} onPress={() => {
            setDraft({ ...draft, [key]: value }); setExpanded(undefined);
          }} />)}</View>}
      </View>;
    })}
    <Field label={t("Days since symptoms began", "లక్షణాలు మొదలై ఎన్ని రోజులు?")} value={draft.duration_days}
      onChangeText={(duration_days) => setDraft({ ...draft, duration_days })} maxLength={3} keyboardType="number-pad" editable={!busy} />
    <Field label={t("Field conditions (optional)", "పొలం పరిస్థితులు (ఐచ్ఛికం)")} multiline maxLength={700} value={draft.field_conditions}
      onChangeText={(field_conditions) => setDraft({ ...draft, field_conditions })} editable={!busy} />
    <Field label={t("Describe symptoms", "లక్షణాలను వివరించండి")} multiline maxLength={700} value={draft.description}
      onChangeText={(description) => setDraft({ ...draft, description })} editable={!busy} />
    <View style={styles.row}>
      <Action label={t("Take crop photo", "పంట ఫోటో తీయండి")} disabled={busy} onPress={() => void takePhoto()} />
      <Action label={status === "recording" ? t("Stop recording", "రికార్డింగ్ ఆపండి") : t("Record symptoms", "లక్షణాలు రికార్డ్ చేయండి")}
        onPress={() => status === "recording" ? void stopRecording() : void record()} disabled={busy && status !== "recording"} secondary />
    </View>
    {status === "recording" && <Text accessibilityLiveRegion="polite" style={styles.label}>
      {t("Recording. Stops after 25 seconds.", "రికార్డింగ్ జరుగుతోంది. 25 సెకన్లకు ఆగుతుంది.")}</Text>}
    {!!image && <>
      <Image source={{ uri: image }} style={{ height: 220, width: "100%" }} resizeMode="contain" accessible
        accessibilityLabel={t("Selected crop photo", "ఎంచుకున్న పంట ఫోటో")} />
      <Action label={t("Remove photo", "ఫోటో తొలగించండి")} secondary disabled={busy} onPress={() => setPhoto("")} />
    </>}
    {!!audio && <View style={styles.row}>
      <Action label={playback.playing ? t("Pause recording preview", "రికార్డింగ్ వినడం ఆపండి") : t("Play recording preview", "రికార్డింగ్ వినండి")}
        secondary disabled={busy} onPress={() => {
          if (playback.playing) player.pause();
          else void player.seekTo(0).then(() => player.play());
        }} />
      <Action label={t("Remove recording", "రికార్డింగ్ తొలగించండి")} secondary disabled={busy} onPress={() => setRecording("")} />
    </View>}
    <Text style={styles.copy}>{t(...privacyCopy)}</Text>
    <View style={styles.row}>
      <Switch value={consent} onValueChange={setConsent} disabled={busy}
        accessibilityLabel={t("Consent to Sarvam processing", "సర్వం పరిశీలనకు అనుమతి")} />
      <Text style={styles.label}>{t("Consent to Sarvam processing", "సర్వం పరిశీలనకు అనుమతి")}</Text>
    </View>
    <View style={styles.row}>
      <Action label={t("Assess symptoms", "లక్షణాలు పరిశీలించండి")} disabled={busy || !assessmentReady(draft, !!image || !!audio, consent)}
        onPress={() => void submit()} />
      <Action label={t("Clear assessment", "పరిశీలన వివరాలు తొలగించండి")} secondary disabled={busy} onPress={() => {
        setPhoto(""); setRecording(""); setAnswer(undefined); setConsent(false); setError(""); setDraft(emptyAssessment);
      }} />
    </View>
    {status === "sending" && <>
      <ActivityIndicator color={forest} accessibilityLabel={t("Assessing symptoms", "లక్షణాలు పరిశీలిస్తోంది")} />
      <Action label={t("Stop waiting", "వేచి ఉండటం ఆపండి")} secondary onPress={() => request.current?.abort()} />
    </>}
    {!!error && <Text accessibilityRole="alert" style={styles.error}>{error}</Text>}
    {answer && <Card title={t("Preliminary result", "ప్రాథమిక ఫలితం")}>
      <Text style={styles.copy} accessibilityLiveRegion="polite">{answer.summary}</Text>
      {answer.image_unavailable && <Text style={styles.copy}>{t("Photo analysis was unavailable. No observations were taken from the photo.", "ఫోటో పరిశీలన అందుబాటులో లేదు. ఫోటో నుంచి లక్షణాలు తీసుకోలేదు.")}</Text>}
      {answer.voice_unavailable && <Text style={styles.copy}>{t("The recording could not be used. You can type the description.", "రికార్డింగ్ ఉపయోగించలేకపోయాం. వివరాలను టైప్ చేయవచ్చు.")}</Text>}
      {answer.uncertainty !== "preliminary" && <Text style={styles.label}>{t("Limited evidence", "ఆధారాలు పరిమితం")}</Text>}
      {answer.transcript && <Text style={styles.copy}>{t("What we heard", "విన్న వివరణ")} · {answer.transcript}</Text>}
      {answer.observations.map((row) => <Text key={row.label} style={styles.copy}>{row.label} · {{
        photo: t("From photo", "ఫోటో నుంచి"), reported: t("Reported by you", "మీరు చెప్పినది"), both: t("Photo and description", "ఫోటో, వివరణ"),
      }[row.evidence]}</Text>)}
      {!!answer.possible_causes.length && <Text style={styles.label}>{t("Possible causes", "సంభావ్య కారణాలు")}</Text>}
      {answer.possible_causes.map((cause) => <View key={cause.source_id}>
        <Text style={styles.label}>{cause.label}</Text><Text style={styles.copy}>{cause.why_consider}</Text>
      </View>)}
      {!!answer.next_observations.length && <Text style={styles.label}>{t("What to check next", "తర్వాత ఏం గమనించాలి")}</Text>}
      {answer.next_observations.map((line) => <Text key={line} style={styles.copy}>{line}</Text>)}
      <Text style={styles.label}>{answer.seek_local_help ? t("Local agricultural help", "స్థానిక వ్యవసాయ సహాయం") : t("Agricultural guidance", "వ్యవసాయ మార్గదర్శకం")}</Text>
      {answer.guidance.map((line) => <Text key={line} style={styles.copy}>{line}</Text>)}
      {answer.sources.map((source) => <Text key={source.id} style={styles.label} accessibilityRole="link"
        onPress={() => void Linking.openURL(source.url).catch(() => undefined)}>{source.institution} · {source.title}</Text>)}
    </Card>}
  </Card>;
}
