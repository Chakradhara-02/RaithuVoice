"use client";

import { useRef, useState } from "react";
import { webApi } from "../../shared/api";
import type { FormEvent } from "react";
import { Calculator, ChartNoAxesCombined, Sprout } from "lucide-react";
import { Heading, read } from "./farm-pages";
import { formatPaise, useFarmData } from "./farm-data";
import { useLanguage, useStored } from "./workspace";
import { comparisonKey, cropIds, cropNames, decimalLabel, rupees, unitNames } from "./crop-estimates";
import type { Assumptions, Comparison, ComparisonInput, CropId, SavedComparison, Unit } from "./crop-estimates";

const fields = [
  { id: "yield_per_acre", label: ["Expected yield per acre", "ఎకరాకు అంచనా దిగుబడి"], pattern: "[0-9]{1,6}(\u005c.[0-9]{1,3})?" },
  { id: "price_per_unit_rupees", label: ["Selling price per unit (₹)", "యూనిట్‌కి అంచనా ధర (₹)"], pattern: "[0-9]{1,9}(\u005c.[0-9]{1,2})?" },
  { id: "cost_per_acre_rupees", label: ["Cultivation cost per acre (₹)", "ఎకరాకు సాగు ఖర్చు (₹)"], pattern: "[0-9]{1,9}(\u005c.[0-9]{1,2})?" },
  { id: "additional_expenses_rupees", label: ["Additional expenses for the whole area (₹)", "మొత్తం విస్తీర్ణానికి అదనపు ఖర్చులు (₹)"], pattern: "[0-9]{1,9}(\u005c.[0-9]{1,2})?" },
] as const;

function AssumptionsForm({ previous, pending, onChange, onSubmit }: {
  previous: ComparisonInput | undefined;
  pending: boolean;
  onChange: () => void;
  onSubmit: (input: ComparisonInput) => void;
}) {
  const { t } = useLanguage();
  const { data } = useFarmData();
  const profileArea = data?.profile?.area_acres;
  const [selected, setSelected] = useState<CropId[]>(previous?.crops.map(({ crop }) => crop) ?? [...cropIds]);
  const [unit, setUnit] = useState<Unit>(previous?.unit ?? "quintal");
  const area = useRef<HTMLInputElement>(null);
  function calculate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const rows: Assumptions[] = cropIds.filter((crop) => selected.includes(crop)).map((crop) => ({
      crop,
      yield_per_acre: read(form, `${crop}-yield_per_acre`),
      price_per_unit_rupees: read(form, `${crop}-price_per_unit_rupees`),
      cost_per_acre_rupees: read(form, `${crop}-cost_per_acre_rupees`),
      additional_expenses_rupees: read(form, `${crop}-additional_expenses_rupees`),
    }));
    onSubmit({ area_acres: read(form, "area_acres"), unit, crops: rows });
  }
  return <form className="estimate-form" onSubmit={calculate} onChange={onChange}>
    <fieldset disabled={pending}>
      <section className="card form-card">
        <div className="panel-title"><span className="tile-icon sage"><Calculator size={20} /></span><h2>{t("Comparison assumptions", "పోలిక అంచనాలు")}</h2></div>
        <div className="field-grid estimate-shared">
          <label>{t("Farm area (acres)", "పొలం విస్తీర్ణం (ఎకరాలు)")}<input name="area_acres" ref={area} required type="number" min="0.01" max="100000" step="0.01" inputMode="decimal" defaultValue={previous?.area_acres} /></label>
          <div className="select-field">
            <label htmlFor="production-unit">{t("Production and selling unit", "దిగుబడి, అమ్మకం యూనిట్")}</label>
            <select id="production-unit" name="unit" value={unit} onChange={(event) => setUnit(event.target.value as Unit)}>
              {Object.entries(unitNames).map(([value, names]) => <option value={value} key={value}>{t(names[0], names[1])}</option>)}
            </select>
          </div>
        </div>
        {profileArea && <button type="button" className="secondary mt-3" onClick={() => {
          if (area.current) area.current.value = profileArea;
          onChange();
        }}>{t("Use farm profile area", "పొలం వివరాల విస్తీర్ణం వాడండి")} · {decimalLabel(profileArea)}</button>}
        <p className="storage-note">{t("Use the same area and unit for each crop. Changing the unit changes the labels. Re-enter yield and price for the new unit.", "అన్ని పంటలకు ఒకే విస్తీర్ణం, యూనిట్ వాడండి. యూనిట్ మార్చితే దిగుబడి, ధర మళ్లీ నమోదు చేయండి.")}</p>
      </section>
      <div className="crop-assumptions mt-4">
        {cropIds.map((crop, index) => {
          const enabled = selected.includes(crop);
          const values = previous?.crops.find((row) => row.crop === crop);
          return <section className="card form-card" key={crop} aria-labelledby={`estimate-${crop}`}>
            <div className="panel-title">
              <span className={`tile-icon ${["sage", "earth", "sand"][index]}`}><Sprout size={20} /></span>
              <h2 className="grow" id={`estimate-${crop}`}>{t(...cropNames[crop])}</h2>
              <label className="crop-checkbox"><input type="checkbox" checked={enabled} aria-label={`${t("Include", "చేర్చండి")} ${t(...cropNames[crop])}`} onChange={(event) => {
                setSelected((current) => event.target.checked ? [...current, crop] : current.filter((item) => item !== crop));
              }} /><span>{t("Include", "చేర్చండి")}</span></label>
            </div>
            <fieldset className="field-grid" disabled={!enabled}>
              {fields.map(({ id, label, pattern }) => <label key={id}>
                {t(label[0], label[1])}{id === "yield_per_acre" || id === "price_per_unit_rupees" ? ` · ${t(unitNames[unit][0], unitNames[unit][1])}` : ""}
                <input name={`${crop}-${id}`} type="text" inputMode="decimal" pattern={pattern} maxLength={12} required defaultValue={values?.[id]} />
              </label>)}
            </fieldset>
          </section>;
        })}
      </div>
      <button className="primary mt-5" type="submit" disabled={!selected.length || pending}><Calculator size={19} />{pending ? t("Calculating…", "లెక్కిస్తున్నాం…") : t("Compare crops", "పంటలను పోల్చండి")}</button>
      {!selected.length && <p className="form-notice" role="status">{t("Include at least one crop.", "కనీసం ఒక పంటను చేర్చండి.")}</p>}
    </fieldset>
  </form>;
}

function ResultsTable({ saved }: { saved: SavedComparison }) {
  const { t } = useLanguage();
  const { input, result } = saved;
  const unit = t(unitNames[result.unit][0], unitNames[result.unit][1]);
  const unavailable = t("Unavailable", "అందుబాటులో లేదు");
  const assumptions = result.crops.map((row) => input.crops.find((item) => item.crop === row.crop)!);
  const lines = [
    [t(`Expected yield per acre (${unit})`, `ఎకరాకు అంచనా దిగుబడి (${unit})`), assumptions.map((row) => decimalLabel(row.yield_per_acre))],
    [t(`Assumed selling price per ${unit}`, `అంచనా అమ్మకం ధర (${unit}కి)`), assumptions.map((row) => rupees(row.price_per_unit_rupees))],
    [t("Cultivation cost per acre", "ఎకరాకు సాగు ఖర్చు"), assumptions.map((row) => rupees(row.cost_per_acre_rupees))],
    [t("Additional expenses", "అదనపు ఖర్చులు"), assumptions.map((row) => rupees(row.additional_expenses_rupees))],
    [t(`Expected production (${unit})`, `అంచనా మొత్తం దిగుబడి (${unit})`), result.crops.map((row) => decimalLabel(row.production))],
    [t("Estimated total revenue", "అంచనా మొత్తం ఆదాయం"), result.crops.map((row) => rupees(row.revenue_rupees))],
    [t("Total cultivation cost including extras", "అదనపు ఖర్చులతో మొత్తం సాగు ఖర్చు"), result.crops.map((row) => rupees(row.total_cultivation_cost_rupees))],
    [t("Estimated profit or loss", "అంచనా లాభం లేదా నష్టం"), result.crops.map((row) => rupees(row.profit_rupees))],
    [t("Return on cultivation cost", "సాగు ఖర్చుపై రాబడి"), result.crops.map((row) => row.return_percent === null ? unavailable : `${decimalLabel(row.return_percent, true)}%`)],
    [t(`Break-even price per ${unit}`, `లాభనష్టాలు లేని ధర (${unit}కి)`), result.crops.map((row) => row.break_even_price_rupees === null ? unavailable : rupees(row.break_even_price_rupees))],
  ] as const;
  return <div className="estimate-table-wrap" tabIndex={0} role="region" aria-label={t("Crop comparison table", "పంటల పోలిక పట్టిక")}>
    <table className="estimate-table">
      <caption>{t(`Estimates for ${decimalLabel(result.area_acres)} acres per crop`, `ప్రతి పంటకు ${decimalLabel(result.area_acres)} ఎకరాల అంచనాలు`)}</caption>
      <thead><tr><th scope="col">{t("Measure", "వివరం")}</th>{result.crops.map((row) => <th scope="col" key={row.crop}>{t(...cropNames[row.crop])}</th>)}</tr></thead>
      <tbody>{lines.map(([label, values], rowIndex) => <tr key={label} className={rowIndex === 7 ? "profit-row" : undefined}>
        <th scope="row">{label}</th>{values.map((value, index) => <td className={value.startsWith("−") ? "loss-number" : undefined} key={result.crops[index].crop}>{value}</td>)}
      </tr>)}</tbody>
    </table>
  </div>;
}

function ResultCharts({ result }: { result: Comparison }) {
  const { t } = useLanguage();
  const grossMax = Math.max(1, ...result.crops.flatMap((row) => [Number(row.revenue_rupees), Number(row.total_cultivation_cost_rupees)]));
  const absoluteMax = Math.max(1, ...result.crops.map((row) => Math.abs(Number(row.profit_rupees))));
  return <div className="farm-grid mt-4">
    <section className="card form-card">
      <h2>{t("Estimated revenue and costs", "అంచనా ఆదాయం, ఖర్చులు")}</h2>
      <ul className="estimate-bars">{result.crops.map((row) => <li key={row.crop}>
        <h3>{t(...cropNames[row.crop])}</h3>
        {([["revenue", row.revenue_rupees, t("Revenue", "ఆదాయం")], ["costs", row.total_cultivation_cost_rupees, t("Costs", "ఖర్చులు")]] as const).map(([kind, value, label]) =>
          <div key={kind} className="chart-line"><span>{label}</span><b>{rupees(value)}</b><div className="chart-track" aria-hidden="true"><i className={kind} style={{ width: `${Number(value) / grossMax * 100}%` }} /></div></div>
        )}
      </li>)}</ul>
    </section>
    <section className="card form-card">
      <h2>{t("Estimated profit and loss", "అంచనా లాభనష్టాలు")}</h2>
      <p className="storage-note">{t("Losses extend left of zero. Profits extend right.", "సున్నాకు ఎడమవైపు నష్టం, కుడివైపు లాభం.")}</p>
      <ul className="estimate-bars">{result.crops.map((row) => {
        const value = Number(row.profit_rupees);
        const width = Math.abs(value) / absoluteMax * 50;
        return <li key={row.crop}><div className="chart-line">
          <h3>{t(...cropNames[row.crop])}</h3><b className={value < 0 ? "loss-number" : ""}>{rupees(row.profit_rupees)}</b>
          <div className="chart-track diverging" aria-hidden="true"><i className={value < 0 ? "loss" : "revenue"} style={{ width: `${width}%`, left: `${value < 0 ? 50 - width : 50}%` }} /></div>
        </div></li>;
      })}</ul>
    </section>
  </div>;
}

export function Profitability() {
  const { t } = useLanguage();
  const { data } = useFarmData();
  const [saved, setSaved] = useStored<SavedComparison | null>(comparisonKey, null);
  const [pending, setPending] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [error, setError] = useState("");
  const [announcement, setAnnouncement] = useState("");
  const results = useRef<HTMLElement>(null);

  async function submit(input: ComparisonInput) {
    setPending(true);
    setError("");
    setAnnouncement("");
    try {
      const response = await webApi.fetchRaw("/profitability/compare", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(input),
      });
      const payload = await response.json().catch(() => null);
      if (!response.ok) {
        const details = Array.isArray(payload?.error?.detail) ? payload.error.detail : [];
        const first = details[0];
        if (first) {
          const index = first.loc?.[1] === "crops" && typeof first.loc[2] === "number" ? first.loc[2] : null;
          const crop = index === null ? null : input.crops[index]?.crop;
          const field = fields.find(({ id }) => id === first.loc?.at(-1));
          const label = field ? t(field.label[0], field.label[1]) : first.loc?.at(-1) === "area_acres" ? t("Farm area", "పొలం విస్తీర్ణం") : "";
          setError([crop ? t(...cropNames[crop]) : "", label, first.msg].filter(Boolean).join(" · "));
        } else {
          setError(t("Comparison unavailable. Try again.", "పోలిక అందుబాటులో లేదు. మళ్లీ ప్రయత్నించండి."));
        }
        return;
      }
      if (!payload?.crops?.length) throw new Error("No results");
      setSaved({ input, result: payload });
      setDirty(false);
      setAnnouncement(t("Comparison updated.", "పోలిక నవీకరించబడింది."));
      requestAnimationFrame(() => results.current?.scrollIntoView({ block: "start" }));
    } catch {
      setError(t("Comparison unavailable. Check the connection and try again.", "పోలిక అందుబాటులో లేదు. కనెక్షన్ తనిఖీ చేసి మళ్లీ ప్రయత్నించండి."));
    } finally {
      setPending(false);
    }
  }

  return <>
    <header className="page-heading"><h2 className="subpage-heading">{t("Crop profitability", "పంట లాభాలు")}</h2><p>{t("Compare groundnut, red gram and millets for the same farm area.", "ఒకే పొలం విస్తీర్ణానికి వేరుశనగ, కంది, చిరుధాన్యాలను పోల్చండి.")}</p></header>
    <p className="estimate-disclaimer">{t("All figures are estimates from your inputs. No live market prices are shown.", "అన్ని లెక్కలు మీరు ఇచ్చిన వివరాల ఆధారంగా అంచనాలు. ప్రస్తుత మార్కెట్ ధరలు చూపించబడవు.")}</p>
    <AssumptionsForm key={JSON.stringify(saved?.input)} previous={saved?.input} pending={pending} onChange={() => { setDirty(true); setAnnouncement(""); }} onSubmit={(input) => void submit(input)} />
    {error && <p className="farm-error" role="alert">{error}</p>}
    <p className="form-notice" role="status">{announcement}</p>
    {saved && <section className="estimate-results" ref={results}>
      <div className="section-heading"><h2 className="flex items-center gap-2"><ChartNoAxesCombined size={21} />{t("Comparison results", "పోలిక ఫలితాలు")}</h2></div>
      {dirty && <p className="estimate-disclaimer">{t("Inputs changed. These results are from the last calculation.", "వివరాలు మారాయి. ఇవి గత లెక్కింపు ఫలితాలు.")}</p>}
      <div className="card"><ResultsTable saved={saved} /></div>
      <p className="storage-note">{t("Return is unavailable when costs are zero. Break-even price is unavailable when production is zero.", "ఖర్చు సున్నా అయితే రాబడి శాతం వర్తించదు. దిగుబడి సున్నా అయితే లాభనష్టాలు లేని ధర వర్తించదు.")}</p>
      <ResultCharts result={saved.result} />
    </section>}
    {!!data?.summary.by_crop.length && <section className="card form-card mt-4">
      <h2>{t("Recorded expenses by crop", "పంట వారీగా నమోదైన ఖర్చులు")}</h2>
      <p className="storage-note">{t("These actual records span all saved seasons. They are shown for reference and are not included automatically in estimates.", "నమోదైన ఖర్చులు అన్ని సేవ్ చేసిన సీజన్లకు చెందినవి. అంచనాల్లో ఇవి స్వయంచాలకంగా చేరవు.")}</p>
      <ul className="expense-list">{data.summary.by_crop.map((crop) => <li key={crop.label}><span className="grow break-words">{crop.label}</span><b>{formatPaise(crop.amount_paise)}</b></li>)}</ul>
    </section>}
  </>;
}
