"use client";

import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Save, Sprout } from "lucide-react";
import { MobilePairing } from "./mobile-pairing";
import { Heading, read } from "./farm-pages";
import { openSession, useFarmData } from "./farm-data";
import { useLanguage, useStored } from "./workspace";

import { jsonRequest, webApi } from "../../shared/api";

const legacyDefault = { name: "", district: "", acres: "", crop: "" };

export function FarmProfile() {
  const { t, locale, setLocale } = useLanguage();
  const { data, error, refresh, mutate } = useFarmData();
  const [legacy] = useStored("rv-profile", legacyDefault);
  const [notice, setNotice] = useState("");
  const [failure, setFailure] = useState("");
  const [saving, setSaving] = useState(false);
  const profile = data?.profile;

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const body = new FormData(event.currentTarget);
    setSaving(true);
    setNotice("");
    setFailure("");
    try {
      await mutate("profile", "PUT", {
        name: read(body, "name"), district: read(body, "district"),
        area_acres: read(body, "area_acres"), soil_type: read(body, "soil_type"),
        irrigation_type: read(body, "irrigation_type"),
        crops: read(body, "crops").split(",").map((crop) => crop.trim()).filter(Boolean),
      });
      setNotice(t("Farm profile saved.", "పొలం వివరాలు సేవ్ అయ్యాయి."));
    } catch (error) {
      setFailure(error instanceof Error ? error.message : t("Could not save profile.", "వివరాలు సేవ్ కాలేదు."));
    } finally {
      setSaving(false);
    }
  }

  return <>
    <Heading title={t("Farmer profile & settings", "రైతు వివరాలు, సెట్టింగ్‌లు")} subtitle={t("Manage the farm details used by your dashboard.", "డ్యాష్‌బోర్డ్‌లో చూపించే పొలం వివరాలను నిర్వహించండి.")} />
    {error && <p className="farm-error" role="alert">{t("Could not load farm records.", "పొలం వివరాలు లోడ్ కాలేదు.")} <button type="button" onClick={() => void refresh()}>{t("Retry", "మళ్లీ ప్రయత్నించండి")}</button></p>}
    {!data && !error && <p role="status">{t("Loading farm profile…", "పొలం వివరాలు లోడ్ అవుతున్నాయి…")}</p>}
    {data && <section className="card form-card profile-card">
      <div className="panel-title"><span className="tile-icon sage"><Sprout size={21} /></span><h2>{t("My farm", "నా పొలం")}</h2></div>
      {!profile && legacy.name && <p className="storage-note">{t("Review the details from your old browser profile, fill in the missing fields, and save them.", "పాత బ్రౌజర్ వివరాలు చూసి, మిగిలిన వివరాలను పూరించి సేవ్ చేయండి.")}</p>}
      <form key={JSON.stringify(profile ?? legacy)} className="field-grid" onSubmit={save} onChange={() => setNotice("")}>
        <label>{t("Farmer name", "రైతు పేరు")}<input name="name" defaultValue={profile?.name ?? legacy.name} required maxLength={80} autoComplete="name" /></label>
        <label>{t("District", "జిల్లా")}<input name="district" defaultValue={profile?.district ?? legacy.district} required maxLength={80} /></label>
        <label>{t("Farm area (acres)", "పొలం విస్తీర్ణం (ఎకరాలు)")}<input name="area_acres" type="number" inputMode="decimal" min="0.01" max="100000" step="0.01" defaultValue={profile?.area_acres ?? legacy.acres} required /></label>
        <div className="farm-grid">
          <label>{t("Soil type", "నేల రకం")}<input name="soil_type" defaultValue={profile?.soil_type} maxLength={80} required /></label>
          <label>{t("Irrigation type", "సాగునీటి రకం")}<input name="irrigation_type" defaultValue={profile?.irrigation_type} maxLength={80} required /></label>
        </div>
        <label>{t("Selected crops (comma separated)", "ఎంచుకున్న పంటలు (కామాతో వేరు చేయండి)")}<input name="crops" defaultValue={profile?.crops.join(", ") ?? legacy.crop} maxLength={1600} required /></label>
        <button className="primary" type="submit" disabled={saving}><Save size={18} />{saving ? t("Saving…", "సేవ్ అవుతోంది…") : t("Save profile", "వివరాలు సేవ్ చేయండి")}</button>
      </form>
      {!!failure && <p className="farm-error" role="alert">{failure}</p>}
      <p className="form-notice" role="status">{notice}</p>
    </section>}
    {data && <AiAccess />}
    {data && <MobilePairing />}
    <section className="card form-card profile-card mt-4">
      <h2>{t("Interface language", "యాప్ భాష")}</h2>
      <div className="segment-bar mt-3">
        <button className="secondary" type="button" lang="te" aria-pressed={locale === "te"} onClick={() => setLocale("te")}>తెలుగు</button>
        <button className="secondary" type="button" lang="en" aria-pressed={locale === "en"} onClick={() => setLocale("en")}>English</button>
      </div>
    </section>
  </>;
}

function AiAccess() {
  const { t } = useLanguage();
  const [enabled, setEnabled] = useState<boolean>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function refresh() {
    setError("");
    try {
      await openSession();
      setEnabled((await webApi.request<{ enabled: boolean }>("/farm/ai-access")).enabled);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not check AI access.");
    }
  }

  useEffect(() => { void refresh(); }, []);

  async function activate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const code = read(new FormData(form), "code");
    form.reset();
    setError("");
    setBusy(true);
    try {
      await webApi.request("/farm/ai-access", jsonRequest("POST", { code }));
      setEnabled(true);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not enable AI access.");
    } finally { setBusy(false); }
  }

  return <section className="card form-card profile-card mt-4">
    <h2>{t("AI access", "ఏఐ యాక్సెస్")}</h2>
    {enabled === true && <p role="status">{t("AI is available on this farm and its paired devices.", "ఈ పొలానికి, జత చేసిన పరికరాలకు ఏఐ అందుబాటులో ఉంది.")}</p>}
    {enabled === false && <form className="field-grid" onSubmit={activate}>
      <p>{t("Ask your RaithuVoice administrator for a farm AI access code.", "ఏఐ యాక్సెస్ కోడ్ కోసం రైతువాయిస్ నిర్వాహకుడిని అడగండి.")}</p>
      <label>{t("AI access code", "ఏఐ యాక్సెస్ కోడ్")}<input name="code" type="password" autoComplete="off" minLength={24} maxLength={128} required /></label>
      <button type="submit" className="primary" disabled={busy}>{busy ? t("Checking…", "తనిఖీ చేస్తున్నాం…") : t("Enable AI", "ఏఐ ప్రారంభించండి")}</button>
    </form>}
    {enabled === undefined && (error ? <button className="secondary" type="button" onClick={() => void refresh()}>{t("Retry", "మళ్లీ ప్రయత్నించండి")}</button> : <p role="status">{t("Checking access…", "యాక్సెస్ తనిఖీ చేస్తున్నాం…")}</p>)}
    {error && <p className="farm-error" role="alert">{error}</p>}
  </section>;
}
