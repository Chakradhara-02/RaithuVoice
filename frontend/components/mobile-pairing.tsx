"use client";

import { useState } from "react";
import { webApi } from "../../shared/api";
import type { Pairing } from "../../shared/farm";
import { openSession } from "./farm-data";
import { useLanguage } from "./workspace";

export function MobilePairing() {
  const { t } = useLanguage();
  const [pairing, setPairing] = useState<Pairing>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function generate() {
    setBusy(true);
    setError("");
    setPairing(undefined);
    try {
      await openSession();
      setPairing(await webApi.pair());
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not create a pairing code.");
    } finally {
      setBusy(false);
    }
  }
  return <section className="card form-card profile-card mt-4">
    <h2>{t("Link the mobile app", "మొబైల్ యాప్‌ని అనుసంధానించండి")}</h2>
    <p className="storage-note">{t("Link a phone to access this farm. The code works once and expires in five minutes.", "ఈ పొలం వివరాలను ఫోన్‌లో చూడండి. కోడ్ ఒక్కసారి పనిచేస్తుంది, ఐదు నిమిషాల్లో ముగుస్తుంది.")}</p>
    <button className="secondary mt-3" type="button" disabled={busy} onClick={() => void generate()}>
      {busy ? t("Generating…", "సిద్ధం అవుతోంది…") : t("Generate pairing code", "అనుసంధాన కోడ్ పొందండి")}
    </button>
    {pairing && <label className="field-grid">{t("Paste this code into RaithuVoice Mobile", "ఈ కోడ్‌ను రైతువాయిస్ మొబైల్ యాప్‌లో నమోదు చేయండి")}<input readOnly value={pairing.code} onFocus={(event) => event.currentTarget.select()} /></label>}
    {error && <p role="alert" className="farm-error">{error}</p>}
  </section>;
}
