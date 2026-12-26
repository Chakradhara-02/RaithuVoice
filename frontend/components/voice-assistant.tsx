"use client";

import Link from "next/link";

import { useEffect, useRef, useState } from "react";
import type { ExpenseInput } from "../../shared/farm";
import { apiDetail, webApi } from "../../shared/api";
import { AudioLines, CircleAlert, CloudUpload, Headphones, LoaderCircle, Mic, Sprout, Square } from "lucide-react";
import { VoiceFinance } from "./live-finance";
import { ActionCard, NextFarmPage, VoiceComparison } from "./assistant-action";
import type { ActionState, AssistantPayload, Decision } from "./assistant-action";
import { openSession, useFarmData } from "./farm-data";
import { useLanguage } from "./workspace";

type Phase = "idle" | "permission" | "recording" | "sending";
type Turn = AssistantPayload & { id: string; audio: string | null; actionState?: ActionState };
type Failure = { en: string; te: string; detail?: string };
const RECORD_LIMIT = 29;
const MIMES = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg;codecs=opus", "audio/webm"];

function extension(contentType: string) {
  if (contentType.includes("mp4")) return "m4a";
  if (contentType.includes("ogg")) return "ogg";
  if (contentType.includes("wav")) return "wav";
  return "webm";
}

function errorDetail(body: unknown): string | undefined {
  return apiDetail(body);
}

function requestFailure(response: Response, body: unknown, phase: "voice" | "turn" | "decision"): Failure {
  if (response.status === 429) {
    const value = response.headers.get("Retry-After")?.trim();
    const seconds = value && /^[0-9]+$/.test(value)
      ? Number(value)
      : value ? Math.ceil((Date.parse(value) - Date.now()) / 1000) : 0;
    if (Number.isFinite(seconds) && seconds > 0) {
      return {
        en: `Sarvam is busy. Try again in about ${seconds} seconds.`,
        te: `సర్వం ప్రస్తుతం బిజీగా ఉంది. సుమారు ${seconds} సెకన్ల తర్వాత మళ్లీ ప్రయత్నించండి.`,
      };
    }
    return { en: "Sarvam is busy. Please wait a moment before retrying.", te: "సర్వం ప్రస్తుతం బిజీగా ఉంది. కొద్దిసేపు ఆగి మళ్లీ ప్రయత్నించండి." };
  }
  const detail = errorDetail(body) ?? `HTTP ${response.status}`;
  if (phase === "decision") return { en: "Couldn’t complete the action.", te: "పనిని పూర్తి చేయలేకపోయాము.", detail };
  if (phase === "turn") return { en: "Couldn’t process the request. Try again.", te: "అభ్యర్థనను ప్రాసెస్ చేయలేకపోయాము. మళ్లీ ప్రయత్నించండి.", detail };
  return { en: "Couldn’t process the recording. Try again.", te: "రికార్డింగ్‌ను ప్రాసెస్ చేయలేకపోయాము. మళ్లీ ప్రయత్నించండి.", detail };
}

export function VoiceAssistant() {
  const { t } = useLanguage();
  const { refresh } = useFarmData();
  const [phase, setPhase] = useState<Phase>("idle");
  const [seconds, setSeconds] = useState(0);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [failure, setFailure] = useState<Failure>();
  const [narrate, setNarrate] = useState(true);
  const [preferredLanguage, setPreferredLanguage] = useState<"" | "te-IN" | "en-IN">("");
  const [typed, setTyped] = useState("");
  const [deciding, setDeciding] = useState<string | null>(null);
  const [speaking, setSpeaking] = useState<string | null>(null);
  const [retryUntil, setRetryUntil] = useState(0);
  const [retry, setRetry] = useState<{ path: "voice" | "turn"; options: RequestInit }>();
  const media = useRef<MediaRecorder | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const ticker = useRef<ReturnType<typeof setInterval> | null>(null);
  const cutoff = useRef<ReturnType<typeof setTimeout> | null>(null);
  const currentRequest = useRef<AbortController | null>(null);
  const decisionRequest = useRef<AbortController | null>(null);
  const context = useRef<string[]>([]);
  const mounted = useRef(false);
  const audioUrls = useRef<string[]>([]);
  const historyEnd = useRef<HTMLDivElement>(null);

  useEffect(() => {
    mounted.current = true;
    const urls = audioUrls.current;
    return () => {
      mounted.current = false;
      currentRequest.current?.abort();
      decisionRequest.current?.abort();
      if (media.current) {
        media.current.onstop = null;
        if (media.current.state === "recording") media.current.stop();
      }
      stream.current?.getTracks().forEach((track) => track.stop());
      if (ticker.current) clearInterval(ticker.current);
      if (cutoff.current) clearTimeout(cutoff.current);
      urls.forEach((url) => URL.revokeObjectURL(url));
    };
  }, []);

  useEffect(() => {
    if (turns.length) historyEnd.current?.scrollIntoView({ block: "nearest" });
  }, [turns.length]);

  useEffect(() => {
    if (!retryUntil) return;
    const timer = setTimeout(() => setRetryUntil(0), Math.max(0, retryUntil - Date.now()));
    return () => clearTimeout(timer);
  }, [retryUntil]);

  function waitOnRateLimit(response: Response) {
    if (response.status !== 429) return;
    const value = response.headers.get("Retry-After");
    const seconds = value && /^\\d+$/.test(value) ? Number(value)
      : value ? Math.max(0, Math.ceil((Date.parse(value) - Date.now()) / 1000)) : 0;
    setRetryUntil(Date.now() + (seconds || 5) * 1000);
  }

  function releaseMic() {
    if (ticker.current) clearInterval(ticker.current);
    if (cutoff.current) clearTimeout(cutoff.current);
    stream.current?.getTracks().forEach((track) => track.stop());
    stream.current = null;
    media.current = null;
  }

  function showAnswer(payload: AssistantPayload) {
    if (typeof payload?.reply !== "string" || !payload.reply.trim()) throw new Error("Incomplete assistant response");
    let audio: string | null = null;
    if (payload.audio_base64 && payload.audio_content_type === "audio/wav") {
      try {
        const decoded = Uint8Array.from(atob(payload.audio_base64), (character) => character.charCodeAt(0));
        audio = URL.createObjectURL(new Blob([decoded], { type: payload.audio_content_type }));
        audioUrls.current.push(audio);
      } catch {
        payload = { ...payload, audio_unavailable: true };
      }
    }
    setTurns((previous) => [...previous, {
      ...payload,
      id: crypto.randomUUID(),
      audio,
      actionState: payload.action ? "pending" : undefined,
    }]);
  }

  async function submit(file: File) {
    setFailure(undefined);
    if (!file.size || file.size > 32 * 1024 * 1024) {
      setPhase("idle");
      setFailure({ en: "Choose a non-empty audio file under 32 MiB.", te: "32 MiB లోపు ఆడియో ఫైల్‌ను ఎంచుకోండి." });
      return;
    }
    setPhase("sending");
    const form = new FormData();
    form.append("file", file);
    form.append("narrate", String(narrate));
    if (preferredLanguage) form.append("reply_language", preferredLanguage);
    form.append("context", JSON.stringify(context.current));
    form.append("request_id", crypto.randomUUID());
    await sendTurn("voice", { body: form });
  }

  async function sendTurn(path: "voice" | "turn", options: RequestInit) {
    if (currentRequest.current || retryUntil) return false;
    setFailure(undefined);
    setRetry(undefined);
    setPhase("sending");
    const controller = new AbortController();
    currentRequest.current = controller;
    const timeout = setTimeout(() => controller.abort(), 110_000);
    try {
      await openSession();
      const response = await webApi.fetchRaw(`/farm/assistant/${path}`, {
        method: "POST", ...options, signal: controller.signal,
      });
      const body = await response.json().catch(() => null);
      if (!mounted.current) return false;
      if (!response.ok) {
        waitOnRateLimit(response);
        setFailure(requestFailure(response, body, path));
        if (response.status === 429 || response.status >= 500) setRetry({ path, options });
        return false;
      }
      showAnswer(body);
      context.current = ["clarify", "advice"].includes(body.kind) && body.transcript
        ? [...context.current, body.transcript].slice(-3)
        : [];
      return true;
    } catch {
      if (mounted.current) setRetry({ path, options });
      if (mounted.current) setFailure(controller.signal.aborted
        ? path === "voice"
          ? { en: "The request timed out. Try a shorter recording.", te: "సమయం ముగిసింది. చిన్న రికార్డింగ్‌తో ప్రయత్నించండి." }
          : { en: "The request timed out. Please try again.", te: "సమయం ముగిసింది. దయచేసి మళ్లీ ప్రయత్నించండి." }
        : { en: "Couldn’t get a complete voice response. Try again.", te: "పూర్తి సమాధానం రాలేదు. మళ్లీ ప్రయత్నించండి." });
      return false;
    } finally {
      clearTimeout(timeout);
      if (currentRequest.current === controller) currentRequest.current = null;
      if (mounted.current) setPhase("idle");
    }
  }

  async function decide(actionId: string, decision: Decision, language: AssistantPayload["reply_language"], expenses?: ExpenseInput[]) {
    if (decisionRequest.current || retryUntil) return;
    setFailure(undefined);
    setDeciding(actionId);
    const controller = new AbortController();
    decisionRequest.current = controller;
    const timeout = setTimeout(() => controller.abort(), 35_000);
    try {
      const response = await webApi.fetchRaw(`/farm/assistant/actions/${actionId}/decision`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ decision, reply_language: language, expenses }), signal: controller.signal,
      });
      const body = await response.json().catch(() => null);
      if (!mounted.current) return;
      if (!response.ok || !["confirmed", "cancelled"].includes(body?.kind)) {
        waitOnRateLimit(response);
        setFailure(requestFailure(response, body, "decision"));
        return;
      }
      setTurns((previous) => previous.map((turn) => turn.action?.id === actionId ? { ...turn, actionState: body.kind } : turn));
      showAnswer(body);
      if (body.kind === "confirmed") void refresh();
    } catch {
      if (mounted.current) setFailure({
        en: "Couldn’t get the result. Use the same button to check again.",
        te: "ఫలితం అందలేదు. అదే బటన్‌తో మళ్లీ ప్రయత్నించండి.",
      });
    } finally {
      clearTimeout(timeout);
      decisionRequest.current = null;
      if (mounted.current) setDeciding(null);
    }
  }

  function stopRecording() {
    if (media.current?.state === "recording") {
      setPhase("sending");
      media.current.stop();
    }
  }

  async function startRecording() {
    setFailure(undefined);
    setSeconds(0);
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setFailure({ en: "This browser can’t record here. Upload an audio file instead.", te: "ఈ బ్రౌజర్‌లో రికార్డ్ చేయలేరు. ఆడియో ఫైల్‌ను అప్‌లోడ్ చేయండి." });
      return;
    }
    setPhase("permission");
    try {
      const source = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!mounted.current) {
        source.getTracks().forEach((track) => track.stop());
        return;
      }
      stream.current = source;
      const mime = MIMES.find((type) => MediaRecorder.isTypeSupported(type));
      const recorder = new MediaRecorder(source, mime ? { mimeType: mime } : undefined);
      const chunks: Blob[] = [];
      media.current = recorder;
      recorder.ondataavailable = (event) => {
        if (event.data.size) chunks.push(event.data);
      };
      recorder.onerror = () => {
        recorder.onstop = null;
        releaseMic();
        setPhase("idle");
        setFailure({ en: "Recording failed. Try again or upload a file.", te: "రికార్డింగ్ విఫలమైంది. మళ్లీ ప్రయత్నించండి లేదా ఫైల్‌ను అప్‌లోడ్ చేయండి." });
      };
      recorder.onstop = () => {
        releaseMic();
        const type = recorder.mimeType || chunks[0]?.type || "audio/webm";
        void submit(new File(chunks, `recording.${extension(type)}`, { type }));
      };
      recorder.start();
      const started = performance.now();
      setPhase("recording");
      ticker.current = setInterval(() => setSeconds(Math.floor((performance.now() - started) / 1000)), 200);
      cutoff.current = setTimeout(stopRecording, RECORD_LIMIT * 1000);
    } catch (error) {
      releaseMic();
      if (!mounted.current) return;
      setPhase("idle");
      setFailure(error instanceof DOMException && error.name === "NotAllowedError"
        ? { en: "Microphone access was denied. Allow it in browser settings or upload a recording.", te: "మైక్రోఫోన్ అనుమతి లేదు. బ్రౌజర్‌లో అనుమతి ఇవ్వండి లేదా రికార్డింగ్‌ను అప్‌లోడ్ చేయండి." }
        : { en: "No microphone is available. Connect one or upload a recording.", te: "మైక్రోఫోన్ అందుబాటులో లేదు. కనెక్ట్ చేయండి లేదా రికార్డింగ్‌ను అప్‌లోడ్ చేయండి." });
    }
  }

  const status = {
    idle: t("Record a question", "ప్రశ్నను రికార్డ్ చేయండి"),
    permission: t("Waiting for microphone permission", "మైక్రోఫోన్ అనుమతి కోసం వేచి ఉంది"),
    recording: t("Recording…", "రికార్డ్ చేస్తున్నాము…"),
    sending: t("Preparing your reply…", "సమాధానం సిద్ధమవుతోంది…"),
  }[phase];

  return <>
    <div className="page-heading"><h1>{t("Voice assistant", "వాయిస్ సహాయకుడు")}</h1><p>{t("Speak in Telugu, English, or both. Stop recording when you finish.", "తెలుగులో, ఇంగ్లీషులో లేదా రెండూ కలిపి మాట్లాడండి. పూర్తయ్యాక రికార్డింగ్ ఆపండి.")}</p></div>
    <Link href="/crop-assessment" className="secondary inline-flex mb-4">{t("Assess crop symptoms from a photo", "ఫోటోతో పంట లక్షణాలు పరిశీలించండి")}</Link>
    <div className="voice-grid">
      <section className="voice-capture" aria-label={t("Record your question", "మీ ప్రశ్నను రికార్డ్ చేయండి")}>
        <AudioLines className="voice-mark" size={30} aria-hidden="true" />
        <h2>{t("Talk to RaithuVoice", "రైతువాయిస్‌తో మాట్లాడండి")}</h2>
        <p>{t("Speak clearly for up to 29 seconds.", "29 సెకన్ల వరకు స్పష్టంగా మాట్లాడండి.")}</p>
        <button type="button" className={`mic-control ${phase === "recording" ? "recording" : ""}`}
          disabled={phase === "sending" || phase === "permission" || !!deciding}
          onClick={phase === "recording" ? stopRecording : startRecording}
          aria-label={phase === "recording" ? t("Stop recording", "రికార్డింగ్ ఆపండి") : t("Start recording", "రికార్డింగ్ ప్రారంభించండి")}>
          {phase === "recording" ? <Square size={29} fill="currentColor" /> : phase === "sending" || phase === "permission" ? <LoaderCircle size={32} className="animate-spin" /> : <Mic size={36} />}
        </button>
        <div className="record-status" role="status">{status}{phase === "recording" && <span> 00:{String(seconds).padStart(2, "0")}</span>}</div>
        <label className={`upload-control ${phase !== "idle" || deciding ? "disabled" : ""}`}>
          <CloudUpload size={17} />{t("Upload a recording", "రికార్డింగ్ అప్‌లోడ్ చేయండి")}
          <input type="file" className="sr-only" accept="audio/*,video/webm,video/mp4,.webm,.m4a,.amr,.wma,.opus,.aiff" disabled={phase !== "idle" || !!deciding || !!retryUntil} onChange={(event) => {
            const file = event.target.files?.[0];
            event.target.value = "";
            if (file) void submit(file);
          }} />
        </label>
        <form className="assistant-typed" onSubmit={(event) => {
          event.preventDefault();
          const message = typed.trim();
          if (!message || phase !== "idle" || deciding) return;
          void sendTurn("turn", {
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ message, context: context.current, request_id: crypto.randomUUID(),
              narrate, reply_language: preferredLanguage || (/[\u0c00-\u0c7f]/.test(message) ? "te-IN" : "en-IN") }),
          }).then((sent) => { if (sent && mounted.current) setTyped(""); });
        }}>
          <label htmlFor="assistant-message">{t("Or type a request", "లేదా మీ అభ్యర్థనను టైప్ చేయండి")}</label>
          <label>{t("Reply language", "సమాధాన భాష")}<select value={preferredLanguage}
            onChange={(event) => setPreferredLanguage(event.target.value as typeof preferredLanguage)}>
            <option value="">{t("Automatic", "భాష గుర్తింపు")}</option><option value="te-IN">తెలుగు</option><option value="en-IN">English</option>
          </select></label>
          <label><input type="checkbox" checked={narrate} onChange={(event) => setNarrate(event.target.checked)} />
            {" "}{t("Include spoken replies", "సమాధానాన్ని వినిపించండి")}</label>
          <div><input id="assistant-message" value={typed} maxLength={1200} onChange={(event) => setTyped(event.target.value)} disabled={phase !== "idle" || !!deciding || !!retryUntil} /><button className="secondary" disabled={!typed.trim() || phase !== "idle" || !!deciding || !!retryUntil}>{t("Send", "పంపండి")}</button></div>
        </form>
      </section>
      <section className="card conversation" aria-labelledby="conversation-title" aria-busy={phase === "sending"}>
        <div className="conversation-head"><span className="tile-icon sage"><Sprout size={20} /></span><div><h2 id="conversation-title">{t("Conversation", "సంభాషణ")}</h2><small>{t("Transcripts and spoken replies", "లిప్యంతరీకరణ, వాయిస్ సమాధానాలు")}</small></div></div>
        {failure && <div className="voice-error" role="alert"><CircleAlert size={20} /><div>{t(failure.en, failure.te)}{failure.detail && <small lang="en">{failure.detail}</small>}</div></div>}
        {retry && <button type="button" className="secondary m-3" disabled={phase !== "idle" || !!deciding || !!retryUntil} onClick={() => void sendTurn(retry.path, retry.options)}>{t("Retry same request", "అదే అభ్యర్థనను మళ్లీ ప్రయత్నించండి")}</button>}
        {!turns.length && !failure && <div className="conversation-empty"><Headphones size={31} /><p>{t("Your question and reply will appear here.", "మీ ప్రశ్న, సమాధానం ఇక్కడ కనిపిస్తాయి.")}</p></div>}
        <div className="turns" aria-live="polite">
          {turns.map((turn) => <article className="turn" key={turn.id}>
            {turn.transcript && <div className="transcript bubble"><small>{t("Your request", "మీ అభ్యర్థన")}</small><p>{turn.transcript}</p></div>}
            <div className="reply bubble"><small>RaithuVoice</small><p lang={turn.reply_language?.slice(0, 2)}>{turn.reply}</p>
              {turn.audio && <audio controls autoPlay={turn.kind === "confirmed"} preload="metadata" src={turn.audio} aria-label={t("Play spoken reply", "సమాధానం వినండి")}
                onPlay={() => setSpeaking(turn.id)}
                onPause={() => setSpeaking((current) => current === turn.id ? null : current)}
                onEnded={() => setSpeaking((current) => current === turn.id ? null : current)} />}
              {speaking === turn.id && <small role="status">{t("Speaking…", "మాట్లాడుతున్నాం…")}</small>}
              {turn.audio_unavailable && <small>{t("Audio is unavailable. The text above is the result.", "ఆడియో అందుబాటులో లేదు. ఫలితం పైన ఉంది.")}</small>}
              {turn.next_page && <NextFarmPage href={turn.next_page} />}
              {!!turn.sources?.length && <details className="advice-references">
                <summary>{t("Sources and official links", "ఆధారాలు, అధికారిక లింకులు")}</summary>
                <ul>{turn.sources.map((source) => <li key={source.id}><a href={source.url} target="_blank" rel="noreferrer" lang="en">{source.institution} · {source.title}</a></li>)}</ul>
              </details>}
            </div>
            {turn.action && <ActionCard preview={turn.action} state={turn.actionState ?? "pending"} busy={!!deciding || phase !== "idle" || !!retryUntil} onDecision={(decision, expenses) => void decide(turn.action!.id, decision, preferredLanguage || turn.reply_language, expenses)} />}
            {turn.financial && <VoiceFinance result={turn.financial} />}
            {turn.comparison && <VoiceComparison comparison={turn.comparison} />}
          </article>)}
          <div ref={historyEnd} />
        </div>
      </section>
    </div>
  </>;
}
