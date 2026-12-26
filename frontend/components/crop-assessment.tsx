"use client";

import { useEffect, useRef, useState } from "react";
import { Camera, Mic, Square } from "lucide-react";
import { webApi } from "../../shared/api";
import {
  assessmentDetails, assessmentFields, assessmentOptions, assessmentPath, assessmentReady,
  emptyAssessment, mediaLimit, privacyCopy, recordingSeconds,
} from "../../shared/crop-assessment";
import type { AssessmentResult } from "../../shared/crop-assessment";
import { openSession } from "./farm-data";
import { Heading } from "./farm-pages";
import { useLanguage } from "./workspace";

function usePreview(file: File | undefined) {
  const [url, setUrl] = useState("");
  useEffect(() => {
    if (!file) { setUrl(""); return; }
    const next = URL.createObjectURL(file);
    setUrl(next);
    return () => URL.revokeObjectURL(next);
  }, [file]);
  return url;
}

export function CropAssessmentPage() {
  const { t, locale } = useLanguage();
  const [draft, setDraft] = useState(emptyAssessment);
  const [image, setImage] = useState<File>();
  const [audio, setAudio] = useState<File>();
  const [consent, setConsent] = useState(false);
  const [timing, setTiming] = useState<"idle" | "starting" | "recording" | "finishing">("idle");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<AssessmentResult>();
  const [error, setError] = useState("");
  const stream = useRef<MediaStream | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const recordingTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const request = useRef<AbortController | null>(null);
  const active = useRef(true);
  const imageUrl = usePreview(image);
  const audioUrl = usePreview(audio);

  useEffect(() => {
    active.current = true;
    return () => {
      active.current = false;
      if (recordingTimer.current) clearTimeout(recordingTimer.current);
      if (recorder.current?.state === "recording") recorder.current.stop();
      stream.current?.getTracks().forEach((track) => track.stop());
      request.current?.abort();
    };
  }, []);

  function stopRecording() {
    if (recordingTimer.current) clearTimeout(recordingTimer.current);
    if (recorder.current?.state === "recording") {
      setTiming("finishing");
      recorder.current.stop();
    }
  }

  async function record() {
    setError("");
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setError(t("Microphone recording is unavailable here. You can type your description.", "ఇక్కడ మైక్రోఫోన్ అందుబాటులో లేదు. వివరాలను టైప్ చేయవచ్చు."));
      return;
    }
    setTiming("starting");
    try {
      const source = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!active.current) { source.getTracks().forEach((track) => track.stop()); return; }
      stream.current = source;
      const mime = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg;codecs=opus"].find((type) => MediaRecorder.isTypeSupported(type));
      const next = new MediaRecorder(source, mime ? { mimeType: mime } : undefined);
      recorder.current = next;
      const parts: Blob[] = [];
      let failed = false;
      next.ondataavailable = (event) => { if (event.data.size) parts.push(event.data); };
      next.onerror = () => {
        failed = true;
        if (active.current) setError(t("Recording failed. You can type your description.", "రికార్డింగ్ విఫలమైంది. వివరాలను టైప్ చేయండి."));
      };
      next.onstop = () => {
        if (recordingTimer.current) clearTimeout(recordingTimer.current);
        source.getTracks().forEach((track) => track.stop());
        stream.current = null;
        if (!active.current) return;
        const type = next.mimeType || "audio/webm";
        const extension = type.includes("mp4") ? "m4a" : type.includes("ogg") ? "ogg" : "webm";
        const file = new File(parts, "symptoms." + extension, { type });
        if (!failed && file.size > 0 && file.size <= mediaLimit) setAudio(file);
        else if (!failed) setError(t("Record a shorter, non-empty description.", "చిన్న వివరణను మళ్లీ రికార్డ్ చేయండి."));
        setTiming("idle");
      };
      next.start();
      setTiming("recording");
      recordingTimer.current = setTimeout(stopRecording, recordingSeconds * 1000);
    } catch {
      stream.current?.getTracks().forEach((track) => track.stop());
      stream.current = null;
      if (active.current) {
        setError(t("Microphone access failed. Check permission or type your description.", "మైక్రోఫోన్ అందలేదు. అనుమతి చూడండి లేదా వివరాలను టైప్ చేయండి."));
        setTiming("idle");
      }
    }
  }

  async function submit() {
    if (request.current || !assessmentReady(draft, !!image || !!audio, consent)) return;
    setError(""); setBusy(true); setResult(undefined);
    const controller = new AbortController();
    request.current = controller;
    const timer = setTimeout(() => controller.abort(), 65000);
    try {
      await openSession();
      const body = new FormData();
      body.append("details", assessmentDetails(draft, locale === "en" ? "en" : "te", consent));
      if (image) body.append("image", image);
      if (audio) body.append("audio", audio);
      const received = await webApi.request<AssessmentResult>(assessmentPath, { method: "POST", body, signal: controller.signal });
      if (!active.current || controller.signal.aborted) return;
      setResult(received); setImage(undefined); setAudio(undefined); setConsent(false);
    } catch (failure) {
      if (active.current && !controller.signal.aborted) setError((failure as Error).message);
    } finally {
      clearTimeout(timer);
      request.current = null;
      if (active.current) {
        if (controller.signal.aborted) setError(t("Processing stopped. You can retry or remove the files.", "పరిశీలన ఆగింది. మళ్లీ ప్రయత్నించండి లేదా ఫైళ్లను తొలగించండి."));
        setBusy(false);
      }
    }
  }

  function clear() {
    setResult(undefined); setAudio(undefined); setImage(undefined); setConsent(false); setError(""); setDraft(emptyAssessment);
  }

  return <>
    <Heading title={t("Crop symptom assessment", "పంట లక్షణాల పరిశీలన")} subtitle={t("Share a crop photo, record a description, or type what you see.", "పంట ఫోటో పంపండి, లక్షణాలను మాట్లాడి చెప్పండి లేదా టైప్ చేయండి.")} />
    <p className="mb-3">{t("If damage is spreading quickly, contact your local agricultural officer or KVK promptly.", "నష్టం వేగంగా వ్యాపిస్తే వెంటనే స్థానిక వ్యవసాయ అధికారి లేదా కేవీకేను సంప్రదించండి.")}</p>
    <form className="card form-card" onSubmit={(event) => { event.preventDefault(); void submit(); }}>
      <fieldset className="field-grid" disabled={busy}>
        <div className="farm-grid">
          {assessmentFields.map(([field, en, te]) => <label key={field}>{t(en, te)}
            <select value={draft[field]} required onChange={(event) => setDraft({ ...draft, [field]: event.target.value })}>
              {field === "crop" && <option value="">{t("Choose a crop", "పంటను ఎంచుకోండి")}</option>}
              {assessmentOptions[field].map(([value, english, telugu]) => <option key={value} value={value}>{t(english, telugu)}</option>)}
            </select>
          </label>)}
          <label>{t("Days since symptoms began", "లక్షణాలు మొదలై ఎన్ని రోజులు?")}
            <input type="number" inputMode="numeric" min={0} max={365} required value={draft.duration_days}
              onChange={(event) => setDraft({ ...draft, duration_days: event.target.value })} />
          </label>
        </div>
        <label>{t("Field conditions (optional)", "పొలం పరిస్థితులు (ఐచ్ఛికం)")}
          <textarea maxLength={700} rows={2} value={draft.field_conditions} onChange={(event) => setDraft({ ...draft, field_conditions: event.target.value })}
            placeholder={t("Recent rain, irrigation or changes in the field", "ఇటీవలి వాన, సాగునీరు లేదా పొలంలో మార్పులు")} />
        </label>
        <label>{t("Describe symptoms", "లక్షణాలను వివరించండి")}
          <textarea rows={3} maxLength={700} value={draft.description} onChange={(event) => setDraft({ ...draft, description: event.target.value })} />
        </label>
        <div className="farm-grid">
          <section className="card form-card">
            <h2 className="panel-title"><Camera aria-hidden="true" size={20} /> {t("Crop photo", "పంట ఫోటో")}</h2>
            <label>{t("Choose a JPG or PNG (up to 8 MiB)", "JPG లేదా PNG ఎంచుకోండి (8 MiB వరకు)")}
              <input key={image ? "selected" : "empty"} type="file" accept="image/jpeg,image/png,.jpg,.jpeg,.png"
                onChange={(event) => {
                  const file = event.target.files?.[0];
                  if (!file) return;
                  if (file.size > mediaLimit) { setError(t("The photo must be no larger than 8 MiB.", "ఫోటో 8 MiB కంటే తక్కువగా ఉండాలి.")); return; }
                  setError(""); setImage(file);
                }} />
            </label>
            {image && imageUrl && <img className="max-h-60 max-w-full object-contain" src={imageUrl} alt={t("Selected crop photo", "ఎంచుకున్న పంట ఫోటో")} />}
            {image && <button type="button" className="secondary" onClick={() => setImage(undefined)}>{t("Remove photo", "ఫోటో తొలగించండి")}</button>}
          </section>
          <section className="card form-card">
            <h2>{t("Voice description", "మాటల్లో వివరణ")}</h2>
            <button type="button" className="secondary inline-flex gap-2" disabled={timing === "starting" || timing === "finishing"}
              onClick={timing === "recording" ? stopRecording : () => void record()}>
              {timing === "recording" ? <><Square size={18} />{t("Stop recording", "రికార్డింగ్ ఆపండి")}</>
                : <><Mic size={18} />{t("Record symptoms", "లక్షణాలు రికార్డ్ చేయండి")}</>}
            </button>
            {timing === "recording" && <p role="status">{t("Recording. Stops after 25 seconds.", "రికార్డింగ్ జరుగుతోంది. 25 సెకన్లకు ఆగుతుంది.")}</p>}
            {timing === "starting" && <p role="status">{t("Waiting for microphone access…", "మైక్రోఫోన్ అనుమతి కోసం వేచి ఉంది…")}</p>}
            {audio && audioUrl && <audio controls src={audioUrl} aria-label={t("Preview recording", "రికార్డింగ్ వినండి")} />}
            {audio && <button type="button" className="secondary" disabled={timing !== "idle"} onClick={() => setAudio(undefined)}>{t("Remove recording", "రికార్డింగ్ తొలగించండి")}</button>}
          </section>
        </div>
        <p id="assessment-privacy">{t(...privacyCopy)}</p>
        <label><input type="checkbox" checked={consent} aria-describedby="assessment-privacy"
          onChange={(event) => setConsent(event.target.checked)} /> {t("I agree to send this assessment to Sarvam", "ఈ పరిశీలన వివరాలను సర్వంకు పంపడానికి అంగీకరిస్తున్నాను")}</label>
        <div className="farm-controls">
          <button className="primary" disabled={timing !== "idle" || !assessmentReady(draft, !!image || !!audio, consent)}>
            {busy ? t("Assessing…", "పరిశీలిస్తోంది…") : t("Assess symptoms", "లక్షణాలు పరిశీలించండి")}
          </button>
          <button type="button" className="secondary" disabled={timing !== "idle"} onClick={clear}>{t("Clear assessment", "పరిశీలన వివరాలు తొలగించండి")}</button>
        </div>
      </fieldset>
      {busy && <button type="button" className="secondary mt-3" onClick={() => request.current?.abort()}>{t("Stop waiting", "వేచి ఉండటం ఆపండి")}</button>}
      {error && <p role="alert" className="farm-error">{error}</p>}
    </form>
    {result && <section className="card form-card my-4" aria-label={t("Assessment result", "పరిశీలన ఫలితం")}>
      <h2>{t("Preliminary result", "ప్రాథమిక ఫలితం")}</h2>
      <p role="status">{result.summary}</p>
      {result.image_unavailable && <p role="status">{t("Photo analysis was unavailable. No observations were taken from the photo.", "ఫోటో పరిశీలన అందుబాటులో లేదు. ఫోటో నుంచి లక్షణాలు తీసుకోలేదు.")}</p>}
      {result.voice_unavailable && <p role="status">{t("The recording could not be used. You can type the description.", "రికార్డింగ్ ఉపయోగించలేకపోయాం. వివరాలను టైప్ చేయవచ్చు.")}</p>}
      {result.uncertainty !== "preliminary" && <p><strong>{t("Limited evidence", "ఆధారాలు పరిమితం")}</strong></p>}
      {result.transcript && <p>{t("What we heard", "విన్న వివరణ")} · {result.transcript}</p>}
      {!!result.observations.length && <><h3>{t("Observations", "గమనించిన లక్షణాలు")}</h3>
        <ul className="list-disc pl-5">{result.observations.map((row) => <li key={row.label}>{row.label} · {{
          photo: t("From photo", "ఫోటో నుంచి"), reported: t("Reported by you", "మీరు చెప్పినది"), both: t("Photo and your description", "ఫోటో, మీ వివరణ"),
        }[row.evidence]}</li>)}</ul></>}
      {!!result.possible_causes.length && <><h3>{t("Possible causes", "సంభావ్య కారణాలు")}</h3>
        <ul className="list-disc pl-5">{result.possible_causes.map((row) => <li key={row.source_id}><strong>{row.label}</strong> · {row.why_consider}</li>)}</ul></>}
      {!!result.next_observations.length && <><h3>{t("What to check next", "తర్వాత ఏం గమనించాలి")}</h3>
        <ul className="list-disc pl-5">{result.next_observations.map((line) => <li key={line}>{line}</li>)}</ul></>}
      <h3>{result.seek_local_help ? t("Local agricultural help", "స్థానిక వ్యవసాయ సహాయం") : t("Agricultural guidance", "వ్యవసాయ మార్గదర్శకం")}</h3>
      <ul className="list-disc pl-5">{result.guidance.map((line) => <li key={line}>{line}</li>)}</ul>
      <h3>{t("Official references", "అధికారిక ఆధారాలు")}</h3>
      <ul className="list-disc pl-5">{result.sources.map((source) => <li key={source.id}><a href={source.url} target="_blank" rel="noreferrer">{source.institution} · {source.title}</a></li>)}</ul>
    </section>}
  </>;
}
