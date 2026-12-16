import { useEffect, useState } from "react";
import { get, patch, post, postForm } from "./api";

const FAMILIES = [
  { id: "", label: "All parts" },
  { id: "BRG-DGBB", label: "Bearings" },
  { id: "SEAL-RSS", label: "Oil seals" },
  { id: "VBELT", label: "V-belts" },
  { id: "CHAIN", label: "Chain" },
];

const REASON: Record<string, string> = {
  no_match: "Not recognised",
  ambiguous: "More than one match",
  unit_set: "Unit is set or pair, check the piece count",
  qty_missing: "Quantity missing",
  confirm_seal: "Oil seal? Confirm",
  bearing_or_seal: "Bearing or oil seal?",
  ask_width: "Size unclear",
  which_part: "More than one part",
  unknown_designation: "Number not in the size table",
};

export default function Stores() {
  const [members, setMembers] = useState<any[]>([]);
  const [memberId, setMemberId] = useState<number | null>(null);
  const [data, setData] = useState<any>(null);
  const [q, setQ] = useState("");
  const [family, setFamily] = useState("");
  const [preview, setPreview] = useState<any>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [fix, setFix] = useState<Record<number, string>>({});

  useEffect(() => {
    get("/api/members").then((ms) => {
      const list = ms.filter((m: any) => m.type !== "association");
      setMembers(list);
      setMemberId(list[0]?.id ?? null);
    });
  }, []);

  async function load() {
    if (!memberId) return;
    setData(await get(`/api/stock?member_id=${memberId}&q=${encodeURIComponent(q)}&family=${family}`));
  }

  useEffect(() => {
    load();
  }, [memberId, q, family]);

  async function upload(f: File, kind: "sheet" | "photo") {
    const fd = new FormData();
    fd.append("member_id", String(memberId));
    fd.append("file", f);
    setMsg(kind === "photo" ? "Reading the register photo" : "Reading the sheet");
    try {
      const r = await postForm(kind === "photo" ? "/api/stock/register-photo" : "/api/stock/import", fd);
      if (!r.rows) {
        setMsg("Could not read that photo. Try a sharper, flatter shot, or upload the sheet.");
        return;
      }
      setPreview(r);
      setMsg(null);
    } catch (e: any) {
      setMsg(`Upload failed: ${e.message}`);
    }
  }

  async function commit() {
    const r = await post(`/api/stock/import/${preview.id}/commit`);
    setMsg(`Saved ${r.saved} lines. ${r.review} sent to review.`);
    setPreview(null);
    load();
  }

  async function confirmAll() {
    const r = await post("/api/stock/confirm", { member_id: memberId });
    setMsg(`Confirmed ${r.confirmed} lines as still in stock today.`);
    load();
  }

  async function setQty(id: number, qty: number) {
    await patch(`/api/stock/${id}`, { qty });
    load();
  }

  async function fixItem(id: number) {
    const r = await post(`/api/review/${id}/fix`, { text: fix[id] ?? "" });
    if (r.status !== "ok") setMsg(`Still not recognised: ${fix[id]}`);
    load();
  }

  async function dropItem(id: number) {
    await post(`/api/review/${id}/drop`);
    load();
  }

  const member = members.find((m) => m.id === memberId);

  return (
    <div className="stores">
      <div className="stores-head">
        <label>
          <span>Member</span>
          <select value={memberId ?? ""} onChange={(e) => setMemberId(Number(e.target.value))}>
            {members.map((m) => (
              <option key={m.id} value={m.id}>
                {m.name}
              </option>
            ))}
          </select>
        </label>
        <div className="uploads">
          <label className="filebtn">
            Upload Excel or CSV
            <input type="file" accept=".xlsx,.xlsm,.csv,.txt" hidden onChange={(e) => e.target.files?.[0] && upload(e.target.files[0], "sheet")} />
          </label>
          <label className="filebtn">
            Upload register photo
            <input type="file" accept="image/*" hidden onChange={(e) => e.target.files?.[0] && upload(e.target.files[0], "photo")} />
          </label>
          <button onClick={confirmAll}>Confirm all as still in stock</button>
        </div>
      </div>
      {msg && <p className="notice" role="status">{msg}</p>}

      {preview && (
        <section className="preview">
          <h2>
            Check before saving: {preview.n_ok} lines read, {preview.n_review} need review
          </h2>
          <table>
            <thead>
              <tr>
                <th scope="col">As written</th>
                <th scope="col">Read as</th>
                <th scope="col">Qty</th>
                <th scope="col">Status</th>
              </tr>
            </thead>
            <tbody>
              {preview.rows.map((r: any, i: number) => (
                <tr key={i} className={r.status}>
                  <td>{(r.raws ?? [r.raw]).join(" / ")}</td>
                  <td>{r.display ?? "-"}</td>
                  <td>{r.qty ?? "-"}</td>
                  <td>{r.status === "ok" ? "Ready" : REASON[r.reason] ?? r.reason}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="preview-actions">
            <button onClick={commit}>Save {preview.n_ok} lines</button>
            <button className="quiet" onClick={() => setPreview(null)}>
              Discard
            </button>
          </div>
        </section>
      )}

      {data && data.review.length > 0 && (
        <section className="review">
          <h2>Needs review ({data.review.length})</h2>
          <p className="sub">These rows were not saved as stock. Retype the part, or drop the row.</p>
          <ul>
            {data.review.map((r: any) => (
              <li key={r.id}>
                <span className="raw">{r.raw_text}</span>
                <span className="why">{REASON[r.reason] ?? r.reason}</span>
                <input
                  aria-label={`Corrected text for ${r.raw_text}`}
                  placeholder="e.g. 6206 ZZ x2"
                  value={fix[r.id] ?? ""}
                  onChange={(e) => setFix({ ...fix, [r.id]: e.target.value })}
                />
                <button onClick={() => fixItem(r.id)}>Save</button>
                <button className="quiet" onClick={() => dropItem(r.id)}>
                  Drop
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="stock">
        <div className="stock-tools">
          <h2>
            {member?.name ?? "Stock"}: {data?.lines.length ?? 0} lines
          </h2>
          <input placeholder="Search, e.g. 6205" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search stock" />
          <div className="chips" role="group" aria-label="Part family">
            {FAMILIES.map((f) => (
              <button key={f.id} className={family === f.id ? "on" : ""} onClick={() => setFamily(f.id)}>
                {f.label}
              </button>
            ))}
          </div>
        </div>
        <table>
          <thead>
            <tr>
              <th scope="col">Part</th>
              <th scope="col">Qty</th>
              <th scope="col">Keep</th>
              <th scope="col">Last confirmed</th>
              <th scope="col">Written as</th>
            </tr>
          </thead>
          <tbody>
            {data?.lines.map((l: any) => (
              <tr key={l.id} className={l.stale ? "stale" : ""}>
                <td>{l.label}</td>
                <td>
                  <input
                    type="number"
                    min={0}
                    defaultValue={l.qty}
                    aria-label={`Quantity of ${l.label}`}
                    onBlur={(e) => Number(e.target.value) !== l.qty && setQty(l.id, Number(e.target.value))}
                  />
                </td>
                <td>{l.minimum_keep || "-"}</td>
                <td>{l.stale ? `${l.days_since} days ago, shown as "may have"` : `${l.days_since} days ago`}</td>
                <td className="raw">{l.raw_texts.join(" / ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
