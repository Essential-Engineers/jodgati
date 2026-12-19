import { useEffect, useState } from "react";
import type { Session } from "./App";
import { get, patch, post, postForm } from "./api";

import PartField, { families, partDetails } from "./PartField";

const FAMILIES = [{ id: "", label: "All parts" }, ...families];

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

export default function Stores({ actor }: { actor: Session }) {
  const memberId = actor.member_id;
  const [busy, setBusy] = useState(false);
  const [entry, setEntry] = useState(0);
  const [data, setData] = useState<any>(null);
  const [q, setQ] = useState("");
  const [family, setFamily] = useState("");
  const [preview, setPreview] = useState<any>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [fix, setFix] = useState<Record<number, string>>({});

  async function load() {
    if (!memberId) return;
    try { setData(await get(`/api/stock?member_id=${memberId}&q=${encodeURIComponent(q)}&family=${family}`)); }
    catch (e: any) { setMsg(e.message); }
  }

  useEffect(() => {
    let active = true;
    if (memberId) get(`/api/stock?member_id=${memberId}&q=${encodeURIComponent(q)}&family=${family}`)
      .then(r => { if (active) setData(r); }).catch(e => setMsg(e.message));
    return () => { active = false; };
  }, [memberId, q, family]);

  async function upload(f: File) {
    setPreview(null);
    const fd = new FormData();
    fd.append("member_id", String(memberId));
    fd.append("file", f);
    setMsg("Reading the sheet");
    try {
      const r = await postForm("/api/stock/import", fd);
      setPreview({ ...r, memberId });
      setMsg(null);
    } catch (e: any) {
      setMsg(`Upload failed: ${e.message}`);
    }
  }

  async function commit() {
    if (preview.memberId !== memberId) return;
    try {
      const r = await post(`/api/stock/import/${preview.id}/commit`);
      setMsg(`Saved ${r.saved} lines. ${r.review} sent to review.`);
    } catch (e: any) { setMsg(e.message); }
    setPreview(null);
    load();
  }

  async function confirmAll() {
    const r = await post("/api/stock/confirm", { member_id: memberId });
    setMsg(`Confirmed ${r.confirmed} lines as still in stock today.`);
    load();
  }

  async function setQty(id: number, qty: number, field = "qty") {
    try { await patch(`/api/stock/${id}`, { [field]: qty }); }
    catch (e: any) { setMsg(e.message); setData(null); }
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

  return (
    <div className="stores">
      <form className="panel stock-entry" onSubmit={async e => {
        e.preventDefault();
        const form = e.currentTarget;
        const data = new FormData(form);
        setBusy(true);
        try {
          await post("/api/stock", { ...partDetails(form), qty: Number(data.get("qty")) });
          form.reset();
          setEntry(n => n + 1);
          setQ(""); setFamily("");
          setMsg("Quantity saved.");
          if (!q && !family) await load();
        } catch (e: any) { setMsg(e.message); }
        finally { setBusy(false); }
      }}>
        <PartField inventory key={entry} />
        <label>Total on hand<input type="number" required name="qty" min={1} max={1000000} /></label>
        <button disabled={busy}>Set quantity</button>
        <small style={{width:"100%"}}>Saving replaces the quantity for this specification.</small>
      </form>
      <div className="stores-head">
        <div className="uploads">
          <label className="filebtn">
            Import Excel or CSV
            <input type="file" accept=".xlsx,.csv" className="sr" onChange={e => {
              const f = e.target.files?.[0];
              if (f) upload(f);
              e.target.value = "";
            }} />
          </label>
          <button className="quiet" disabled={!data?.lines.length || !!q || !!family}
            onClick={() => confirmAll().catch(e => setMsg(e.message))}>Confirm all quantities</button>
        </div>
      </div>
      {msg && <p className="notice" role="status">{msg}</p>}

      {preview && preview.memberId === memberId && (
        <section className="preview">
          {preview.mapping && <div className="actions">
            {["part", "code", "qty", "location"].map(key => <label key={key}>{key} <select
              value={preview.mapping.columns[key] ?? -1} onChange={async e => {
                const columns = { ...preview.mapping.columns, [key]: +e.target.value < 0 ? null : +e.target.value };
                try {
                  const r = await post(`/api/stock/import/${preview.id}/remap`, { columns, header_row: preview.mapping.header_row });
                  const n = r.rows.filter((row: any) => row.status === "ok").length;
                  setPreview({ ...preview, ...r, n_ok: n, n_review: r.rows.length - n });
                } catch (e: any) { setMsg(e.message); }
              }}>
              <option value={-1}>Unused</option>
              {(preview.mapping.header.length ? preview.mapping.header : preview.preview_header[0]).map((h: string, i: number) =>
                <option key={i} value={i}>{h || i + 1}</option>)}
            </select></label>)}
          </div>}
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
                <button onClick={() => fixItem(r.id).catch(e => setMsg(e.message))}>Save</button>
                <button className="quiet" onClick={() => dropItem(r.id).catch(e => setMsg(e.message))}>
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
            {actor.business} · {data?.lines.length ?? 0} lines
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
              <th scope="col">Reserved</th>
              <th scope="col">Keep for us</th>
              <th scope="col">Available</th>
              <th scope="col">Last confirmed</th>
              <th scope="col">Written as</th>
            </tr>
          </thead>
          <tbody>
            {data && !data.lines.length && <tr><td colSpan={7}>{q || family ?
              "No parts match this filter." : "Your inventory is empty. Add a part or import a sheet with Part and Qty columns."}</td></tr>}
            {data?.lines.map((l: any) => (
              <tr key={l.id} className={l.stale ? "stale" : ""}>
                <td>{l.label}</td>
                <td>
                  <input
                    type="number"
                    key={l.qty}
                    min={l.reserved_qty + l.minimum_keep}
                    defaultValue={l.qty}
                    aria-label={`Quantity of ${l.label}`}
                    required max={1000000}
                    onBlur={e => {
                      if (!e.currentTarget.checkValidity()) e.currentTarget.value = String(l.qty);
                      else if (+e.target.value !== l.qty) setQty(l.id, +e.target.value);
                    }}
                  />
                </td>
                <td>{l.reserved_qty}</td>
                <td><input required type="number" min={0} max={l.qty - l.reserved_qty}
                  key={l.minimum_keep} defaultValue={l.minimum_keep}
                  aria-label={`Keep for us: ${l.label}`} onBlur={e => {
                    if (!e.currentTarget.checkValidity()) e.currentTarget.value = String(l.minimum_keep);
                    else if (+e.target.value !== l.minimum_keep) setQty(l.id, +e.target.value, "minimum_keep");
                  }} /></td>
                <td>{l.qty - l.minimum_keep - l.reserved_qty}</td>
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
