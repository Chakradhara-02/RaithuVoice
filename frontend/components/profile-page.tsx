"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import { Save, Sprout } from "lucide-react";
import { Heading, read } from "./farm-pages";
import { useFarmData } from "./farm-data";
import { useLanguage, useStored } from "./workspace";

const legacyDefault = { name: "", district: "", acres: "", crop: "" };

export function FarmProfile() {
  const { t } = useLanguage();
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
    <Heading title={t("Farm profile", "పొలం వివరాలు")} subtitle={t("Manage the farm details used by your dashboard.", "డ్యాష్‌బోర్డ్‌లో చూపించే పొలం వివరాలను నిర్వహించండి.")} />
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
    <p className="storage-note">{t("Saved on the server. This private workspace is linked to this browser. Cross-device sign-in is unavailable.", "వివరాలు సర్వర్‌లో సేవ్ అవుతాయి. ఈ బ్రౌజర్‌కు మాత్రమే ఈ పొలం అనుసంధానమై ఉంటుంది.")}</p>
  </>;
}
