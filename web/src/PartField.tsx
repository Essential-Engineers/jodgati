import { useState } from "react";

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

export default function PartField({ initial = "" }: { initial?: string }) {
  const [family, setFamily] = useState("");
  const selected = families.find(f => f.id === family);
  const prefix = selected?.prefix;
  const help = family === "OEM" ? "For motors, pumps, sensors and other spares, copy the make and full code from the nameplate."
    : prefix ? "Include the metric size, pitch, style and grade. Include length for bolts, studs and screws."
    : family === "BRG-DGBB" ? "Include the seal and clearance from the bearing or box."
    : selected ? "Copy the full designation from the part or packaging."
    : "Choose a type for examples, or enter a complete marking such as Nut M8 or Bolt M10 x 40.";
  return <div className="part-field">
    <label>Part type<select name="family" value={family} onChange={e => setFamily(e.target.value)}>
      <option value="">Auto-detect</option>
      {families.map(f => <option key={f.id} value={f.id}>{f.label}</option>)}
    </select></label>
    <label>{family === "OEM" ? "Make and part number" : prefix ? "Size and specification" : "Part marking"}
      <input key={family} name="marking" required maxLength={100 - (prefix ? prefix.length + 1 : 0)}
        defaultValue={family ? "" : initial} placeholder={"e.g. " + (selected?.example || "Bolt M10 x 40")} />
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
