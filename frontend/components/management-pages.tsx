"use client";

import Link from "next/link";
import { useState } from "react";
import { Plus, Sprout } from "lucide-react";
import { jsonRequest, webApi } from "../../shared/api";
import { Heading, read } from "./farm-pages";
import { useFarmData } from "./farm-data";
import { fixedPoint, LoadState, useRecords } from "./records-ui";
import { useLanguage } from "./workspace";

type Plot = { id: number; name: string; area_hundredths: number };
type Stock = { id: number; name: string; unit: string; quantity_milli: number };

function RecordEditor({ kind }: { kind: "plots" | "inventory" }) {
  const { t } = useLanguage();
  const [offset, setOffset] = useState(0);
  const records = useRecords<(Plot | Stock)[]>(`/farm/${kind}?limit=25&offset=${offset}`);
  const { data, error, refresh } = useFarmData();
  const [editing, setEditing] = useState<Plot | Stock>();
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState("");
  const [notice, setNotice] = useState("");
  const plots = kind === "plots";
  const label = plots ? t("Farm plots", "పొలం భాగాలు") : t("Stock register", "నిల్వల పుస్తకం");
  async function change(method: "POST" | "PUT" | "DELETE", body?: object) {
    setBusy(true); setFailure(""); setNotice("");
    try {
      await webApi.request(`/farm/${kind}${editing ? "/" + editing.id : ""}`,
        method === "DELETE" ? { method } : jsonRequest(method, body ?? {}));
      records.reload();
      setEditing(undefined);
      setNotice(method === "DELETE" ? t("Record deleted.", "వివరం తొలగించబడింది.") : t("Record saved.", "వివరం సేవ్ అయ్యింది."));
      return true;
    } catch (error) { setFailure(error instanceof Error ? error.message : t("Request failed.", "అభ్యర్థన విఫలమైంది.")); return false; }
    finally { setBusy(false); }
  }
  return <div className="farm-grid">
    <section className="card form-card">
      <h2>{editing ? t("Edit record", "వివరం మార్చండి") : plots ? t("Add a plot", "పొలం భాగం జోడించండి") : t("Add stock item", "నిల్వ వస్తువు జోడించండి")}</h2>
      {!data && <LoadState loading={!error} error={error} retry={refresh} />}
      {data && !data.profile && <p className="storage-note">{t("Save a farm profile first.", "ముందుగా పొలం వివరాలు సేవ్ చేయండి.")} <Link className="underline" href="/profile">{t("Open profile", "వివరాలు తెరవండి")}</Link></p>}
      {data?.profile && <form className="field-grid" key={editing?.id ?? "new"} onSubmit={async (event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const values = new FormData(form);
        try {
          const body = plots ? { name: read(values, "name"), area_hundredths: fixedPoint(read(values, "quantity"), 2) }
            : { name: read(values, "name"), unit: read(values, "unit"), quantity_milli: fixedPoint(read(values, "quantity"), 3) };
          if (await change(editing ? "PUT" : "POST", body)) form.reset();
        } catch (error) { setFailure(error instanceof Error ? error.message : "Invalid value."); }
      }}>
        <label>{t("Name", "పేరు")}<input name="name" required maxLength={80} defaultValue={editing?.name} /></label>
        <label>{plots ? t("Area in acres", "విస్తీర్ణం (ఎకరాలు)") : t("Quantity on hand", "నిల్వ పరిమాణం")}<input name="quantity" inputMode="decimal" required defaultValue={editing ? "area_hundredths" in editing ? String(editing.area_hundredths / 100) : String(editing.quantity_milli / 1000) : ""} /></label>
        {!plots && <label>{t("Unit", "యూనిట్")}<input name="unit" required maxLength={80} defaultValue={editing && "unit" in editing ? editing.unit : ""} /></label>}
        <div className="farm-controls">
          <button className="primary" disabled={busy}><Plus size={17} />{t("Save", "సేవ్ చేయండి")}</button>
          {editing && <><button className="secondary" type="button" disabled={busy} onClick={() => setEditing(undefined)}>{t("Cancel", "రద్దు")}</button>
            <button className="secondary" type="button" disabled={busy} onClick={() => { if (window.confirm(t("Delete this record?", "ఈ వివరాన్ని తొలగించాలా?"))) void change("DELETE"); }}>{t("Delete", "తొలగించండి")}</button></>}
        </div>
      </form>}
      {failure && <p className="farm-error" role="alert">{failure}</p>}{notice && <p className="form-notice" role="status">{notice}</p>}
    </section>
    <section className="card form-card">
      <h2>{label}</h2>
      <LoadState error={records.error} retry={records.reload} loading={!records.data} empty={!records.data?.length ? t("No records yet.", "ఇంకా వివరాలు లేవు.") : undefined} />
      <ul className="expense-list">{records.data?.map((row) => <li key={row.id}><div className="grow min-w-0"><strong className="break-words">{row.name}</strong>
        <small>{"area_hundredths" in row ? `${row.area_hundredths / 100} ${t("acres", "ఎకరాలు")}` : `${row.quantity_milli / 1000} ${row.unit}`}</small></div>
        <button className="secondary" type="button" disabled={busy} onClick={() => { setEditing(row); setFailure(""); }}>{t("Edit", "మార్చండి")}</button>
      </li>)}</ul>
      <div className="farm-controls mt-3">{offset > 0 && <button className="secondary" type="button" onClick={() => setOffset(offset - 25)}>{t("Previous", "ముందు")}</button>}
        {records.data?.length === 25 && <button className="secondary" type="button" onClick={() => setOffset(offset + 25)}>{t("Next", "తర్వాత")}</button>}</div>
    </section>
  </div>;
}

export function InventoryPage() {
  const { t } = useLanguage();
  return <><Heading title={t("Inventory", "నిల్వలు")} subtitle={t("Keep track of the seed, supplies, and equipment on your farm.", "మీ పొలంలోని విత్తనాలు, సామగ్రి, పరికరాల నిల్వలను గమనించండి.")} /><RecordEditor kind="inventory" /></>;
}

export function FarmsPage() {
  const { t } = useLanguage();
  const { data, error, refresh } = useFarmData();
  const profile = data?.profile;
  return <>
    <Heading title={t("Farms & crops", "పొలాలు, పంటలు")} subtitle={t("See your farm details, organize plots, and manage crop seasons.", "మీ పొలం వివరాలు, భాగాలు, పంట సీజన్లను నిర్వహించండి.")} />
    <section className="card form-card mb-4">
      <div className="panel-title"><span className="tile-icon sage"><Sprout size={20} /></span><div><h2>{profile?.name ?? t("My farm", "నా పొలం")}</h2>{profile && <p>{profile.district} · {profile.area_acres} {t("acres", "ఎకరాలు")} · {profile.soil_type} · {profile.irrigation_type}</p>}</div></div>
      <LoadState error={error} retry={refresh} loading={!data} empty={!profile ? t("No farm profile saved.", "పొలం వివరాలు ఇంకా సేవ్ కాలేదు.") : undefined} />
      {!!profile?.crops.length && <ul className="crop-tags">{profile.crops.map((crop) => <li key={crop}>{crop}</li>)}</ul>}
      <Link className="secondary inline-flex items-center mt-3" href="/profile">{t("Edit farm profile", "పొలం వివరాలు మార్చండి")}</Link>
    </section>
    <RecordEditor kind="plots" />
    <section className="card form-card mt-4">
      <h2>{t("Cultivation seasons", "సాగు సీజన్లు")}</h2>
      <LoadState error={error} retry={refresh} loading={!data} empty={!data?.seasons.length ? t("No crop seasons saved.", "పంట సీజన్లు ఇంకా లేవు.") : undefined} />
      <ul className="expense-list">{data?.seasons.map((item) => <li key={item.id}><strong>{item.crop}</strong><span>{item.name}</span></li>)}</ul>
      <Link className="secondary inline-flex items-center mt-3" href="/expenses">{t("Manage crop seasons", "పంట సీజన్లు నిర్వహించండి")}</Link>
    </section>
  </>;
}
