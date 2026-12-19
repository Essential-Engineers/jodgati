import { useRef, useState } from "react";
import catalogue from "./catalogue.json";

export const families = [
  { id: "BRG-DGBB", label: "Bearings", example: "6205-2RS1 C3" },
  { id: "NUT", label: "Nuts", example: "M10 hex class 8", prefix: "Nut" },
  { id: "BOLT", label: "Bolts", example: "M10 x 40 hex 8.8", prefix: "Bolt" },
  { id: "SCREW", label: "Screws", example: "M6 x 20 socket", prefix: "Screw" },
  { id: "WASHER", label: "Washers", example: "M8 flat SS304", prefix: "Washer" },
  { id: "STUD", label: "Studs", example: "M12 x 80 8.8", prefix: "Stud" },
  { id: "SEAL-RSS", label: "Oil seals", example: "35x52x7 TC NBR" },
  { id: "VBELT", label: "V-belts", example: "B-42" },
  { id: "CHAIN", label: "Roller chains", example: "08B-1" },
  { id: "OEM", label: "Other / OEM", example: "Siemens 3RT2016-1BB41", prefix: "OEM" },
];

export default function PartField({ initial = "", inventory = false }: { initial?: string; inventory?: boolean }) {
  const [family, setFamily] = useState("");
  const [marking, setMarking] = useState(initial);
  const [query, setQuery] = useState("");
  const picker = useRef<HTMLDetailsElement>(null);
  const normalize = (s: string) => s.toLowerCase().replace(/[\s×-]/g, c => c === "×" ? "x" : "");
  const matches = catalogue.filter(item => {
    const category = families.find(f => f.id === item.family)?.label;
    const keywords = normalize([category, item.marking, item.detail, item.source].join(" "));
    return query.trim().split(/\s+/).every(word => keywords.includes(normalize(word)));
  });
  const selected = families.find(f => f.id === family);
  const prefix = selected?.prefix;
  const help = family === "OEM" ? "For motors, pumps, sensors and other spares, copy the make and full code from the nameplate."
    : prefix ? "Include the metric size, pitch, style and grade. Include length for bolts, studs and screws."
    : family === "BRG-DGBB" ? "Include the seal and clearance from the bearing or box."
    : selected ? "Copy the full designation from the part or packaging."
    : "Choose a type for examples, or enter a complete marking such as Nut M8 or Bolt M10 x 40.";
  return <div className="part-field">
    <details className="catalogue" ref={picker} open={inventory}>
      <summary>Browse parts catalogue · {catalogue.length}</summary>
      <small>Reference parts only. {inventory ? "Select a part and confirm your actual count." : "Local availability depends on supplier stock."}</small>
      <input type="search" aria-label="Search parts catalogue" placeholder="Search M10, bearing, Siemens…"
        value={query} onChange={e => setQuery(e.target.value)}
        onKeyDown={e => { if (e.key === "Enter") e.preventDefault(); }} />
      <div className="catalogue-list">
        {!matches.length && <p>No matches. Enter the marking below to add another part.</p>}
        {matches.map(item => <div key={item.marking}>
          <button type="button" onClick={e => {
            const form = e.currentTarget.form;
            const start = families.find(f => f.id === item.family)?.prefix;
            setFamily(item.family);
            setMarking(start ? item.marking.slice(start.length + 1) : item.marking);
            setQuery("");
            if (picker.current) picker.current.open = false;
            const qty = form?.querySelector<HTMLInputElement>('input[name="qty"], #qty');
            if (qty && inventory) qty.value = "";
            qty?.focus();
          }}>
            <strong>{item.marking}</strong><small>{item.detail}</small>
          </button>
          <a target="_blank" rel="noreferrer" href={item.url} aria-label={item.marking + " at " + item.source}>{item.source} ↗</a>
        </div>)}
      </div>
      <small>Only the marking is copied. Check the source and add any required finish or standard.</small>
    </details>
    <label>Part type<select name="family" value={family} onChange={e => { setFamily(e.target.value); setMarking(""); }}>
      <option value="">Auto-detect</option>
      {families.map(f => <option key={f.id} value={f.id}>{f.label}</option>)}
    </select></label>
    <label>{family === "OEM" ? "Make and part number" : prefix ? "Size and specification" : "Part marking"}
      <input key={family} name="marking" required maxLength={100 - (prefix ? prefix.length + 1 : 0)}
        value={marking} onChange={e => setMarking(e.target.value)} placeholder={"e.g. " + (selected?.example || "Bolt M10 x 40")} />
    </label>
    <small>{help}</small>
  </div>;
}

export function partDetails(form: HTMLFormElement) {
  const data = new FormData(form);
  const family = String(data.get("family") || "");
  const prefix = families.find(f => f.id === family)?.prefix;
  const value = String(data.get("marking") || "").trim();
  const marking = prefix && !new RegExp("\\b" + prefix + "s?\\b", "i").test(value) ? prefix + " " + value : value;
  return { marking, family };
}
