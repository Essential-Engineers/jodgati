import { useState } from "react";
import { post } from "./api";
import { Icon } from "./Icons";
import PartField, { partDetails } from "./PartField";

export const formatRs = (n: number) => "₹" + Math.round(n).toLocaleString("en-IN");

const messages = {
  en: ["Find a factory spare", "Part details", "Photo", "Bearing size", "Quantity", "Needed within", "Line stopped", "Find nearby stock"],
  hi: ["पुर्जा खोजें", "पार्ट नंबर", "फ़ोटो", "वर्नियर", "मात्रा", "समय सीमा", "लाइन बंद है", "आसपास स्टॉक खोजें"],
  mr: ["सुटा भाग शोधा", "भाग क्रमांक", "फोटो", "व्हर्नियर", "संख्या", "वेळ मर्यादा", "लाइन बंद आहे", "जवळचा साठा शोधा"],
};

export default function Search({ user, lang, created, initial }: {
  user: number; lang: string; created: (id: number) => void; initial?: any;
}) {
  const t = messages[lang as keyof typeof messages];
  const [mode, setMode] = useState(0);
  const [mark, setMark] = useState(initial?.marking || "");
  const [qty, setQty] = useState(initial?.qty || 1);
  const [minutes, setMinutes] = useState(initial?.budget || 60);
  const [down, setDown] = useState(initial ? !!initial.stopped : false);
  const [hourly, setHourly] = useState(initial?.hourly_rate ?? 20000);
  const [baseline, setBaseline] = useState(initial?.baseline ?? 24);
  const [dims, setDims] = useState([25, 52, 15]);
  const [hint, setHint] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [options, setOptions] = useState(false);
  async function run(fn: () => Promise<void>) {
    setBusy(true);
    setError("");
    try { await fn(); } catch (e: any) { setError(e.message); }
    finally { setBusy(false); }
  }
  function measure() {
    run(async () => {
      const [id, od, w] = dims;
      const result = await post("/api/identify/vernier", { id, od, w });
      const hit = result.candidates.find((c: any) => /^(60|62|63)/.test(c.designation));
      if (!hit) throw Error("No supported size. Check all three measurements.");
      setMark(hit.designation);
      setHint("Dimensions alone cannot confirm the seal or clearance. Add the suffixes from the package.");
      setMode(0);
    });
  }
  async function submit(form: HTMLFormElement) {
    const r = await post("/api/requests", {
      user_id: user, ...partDetails(form), qty, urgency: down ? "line_down" : "planned",
      hourly_rate: hourly, baseline_hours: baseline, budget_min: minutes,
    });
    created(r.id);
  }
  return <section className="panel search" lang={lang}>
    <h2>{t[0]}</h2>
    {mode === 1 && <div className="drawing">
      <img src="/bearing.png" alt="Example 6205 ball bearing with dimension lines" />
      <span className="outside">Ø 52 mm</span><span className="inside">Ø 25 mm</span>
      <span className="width">15 mm</span><b>6205-2RS1<br />C3</b>
    </div>}
    <div className="methods">
      {(["tag", "vernier"] as const).map((icon, i) => <button key={icon} aria-pressed={mode === i}
        onClick={() => { setMode(i); setError(""); setHint(""); }}><Icon name={icon} />{t[i === 0 ? 1 : 3]}</button>)}
    </div>
    {mode === 0 ? <form onSubmit={e => { e.preventDefault(); run(() => submit(e.currentTarget)); }}>
      {hint && <p className="notice">{hint}</p>}
      <PartField initial={mark} />
      <div className="inputs">
        <div><label htmlFor="qty">{t[4]}</label><div className="stepper">
          <button type="button" aria-label="Decrease quantity" onClick={() => setQty(Math.max(1, qty - 1))}><Icon name="minus" /></button>
          <input id="qty" required type="number" min="1" max="1000000" value={qty || ""} onChange={e => setQty(+e.target.value)} />
          <button type="button" aria-label="Increase quantity" onClick={() => setQty(qty + 1)}><Icon name="plus" /></button>
        </div></div>
        <label>{t[5]}<select aria-describedby="budget" value={minutes} onChange={e => setMinutes(+e.target.value)}>
          {[10, 15, 30, 45, 60, 90, 120, 180, 240].map(m => <option key={m} value={m}>{m} min</option>)}
        </select></label>
      </div>
      <small id="budget">Minutes from sending this request</small>
      <div className="stop between">
        <button className="outage" type="button" role="switch" aria-checked={down} onClick={() => setDown(!down)}>
          <Icon name="pulse" />{t[6]}<i /></button>
        {down ? <button type="button" className="rate" aria-expanded={options}
          onClick={() => setOptions(!options)}>{formatRs(hourly)} / hour</button> : <span>Planned request</span>}
      </div>
      {down ? <p className="notice">Emergency request · Nearby factories with matching surplus can share a spare.</p>
        : <small>Production halted? Turn on “{t[6]}” to request emergency help from other factories.</small>}
      {down && options && <div className="cost-inputs">
        <label>Cost per hour (₹)<input type="number" min={0} required value={hourly} onChange={e => setHourly(+e.target.value)} /></label>
        <label>Assumed outage (hours)<input type="number" required min={1} max={720} value={baseline}
          onChange={e => setBaseline(+e.target.value)} /></label>
      </div>}
      <button className="primary" disabled={busy}><Icon name="search" />{t[7]}</button>
    </form> : <div className="alternate">
      <div className="dimensions">{["Bore (mm)", "Outer Ø (mm)", "Width (mm)"].map((name, i) =>
        <label key={i}>{name}<input type="number" value={dims[i]} onChange={e =>
          setDims(dims.map((v, j) => i === j ? +e.target.value : v))} /></label>)}</div>
      <button className="primary" disabled={busy || dims.some(x => x <= 0)} onClick={measure}>Look up size</button>
    </div>}
    {error && <p role="alert">{error}</p>}
  </section>;
}
