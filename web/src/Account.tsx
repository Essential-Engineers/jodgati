import { useEffect, useState } from "react";
import { get, post } from "./api";
import { Password, type Result } from "./Auth";
import type { Session } from "./App";

export function SupplierStatus({ actor }: { actor: Session }) {
  if (actor.business_type === "factory") return <p className="notice">
    {actor.approved ? <>You can share surplus during emergencies. Set <b>Keep for us</b> in <a href="#stores">Inventory</a> to protect stock for your own line.</>
      : actor.phone && actor.roles.includes("admin")
        ? <>Pickup details submitted. Check <a href="#review">Review</a> to approve your factory if you’re the only reviewer. Otherwise another reviewer must approve it.</>
      : actor.phone ? "Factory sharing is pending reviewer approval. You can prepare your inventory now."
      : <>To share spares in an emergency, <a href="#account">submit factory pickup details</a> for review and list spare parts in Inventory.</>}
  </p>;
  if (actor.approved) return <p>Approved supplier · {actor.area}</p>;
  return <p className="notice">{actor.phone
    ? "Pickup details submitted. A reviewer must approve your business before it receives requests."
    : <>To receive requests, <a href="#account">add your pickup details</a> for review.</>}</p>;
}

export default function Account({ actor, update }: {
  actor: Session; update: (actor: Session, recovery?: string) => void;
}) {
  const [error, setError] = useState("");
  const [pwdError, setPwdError] = useState("");
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);
  return <div className="account-grid">
    <form className="panel" onChange={() => setSaved(false)} onSubmit={async e => {
      e.preventDefault();
      const data = new FormData(e.currentTarget);
      setError(""); setBusy(true);
      try {
        const result = await post<Session>("/api/account/pickup", {
          pickup: data.get("pickup"), phone: data.get("phone"), prep_min: Number(data.get("prep_min")),
          always_open: data.has("always_open"),
        });
        update(result);
        setSaved(true);
      } catch (e: any) { setError(e.message); }
      finally { setBusy(false); }
    }}>
      <h2>{actor.business_type === "factory" ? "Factory sharing" : "Supplier details"}</h2>
      {actor.business_type === "factory" && <small>After approval you can help other factories by sharing spare parts when a line stops.</small>}
      <p>{actor.business} · {actor.area} · {actor.business_type}</p>
      {actor.phone && <SupplierStatus actor={actor} />}
      <small>Only reviewers and buyers with an active reservation see your pickup address and phone number.
        Changing either requires a new review.</small>
      <label>Pickup address<input required minLength={5} maxLength={80} name="pickup" defaultValue={actor.pickup}
        placeholder="Building, gate and street" autoComplete="street-address" /></label>
      <label>Contact number<input required name="phone" type="tel" defaultValue={actor.phone} autoComplete="tel"
        pattern="[+]?[0-9]{10,15}" placeholder="+91 followed by 10 digits" /></label>
      <label>Preparation time in minutes<input required name="prep_min" type="number" min={1} max={240} defaultValue={actor.prep_min} /></label>
      <label className="ack"><input name="always_open" type="checkbox" defaultChecked={actor.always_open} />
        Open 24 hours, every day</label>
      <small>Other suppliers are prioritised from 9 am to 6 pm IST, Monday to Saturday.</small>
      {error && <p role="alert">{error}</p>}
      {saved && <p role="status">Pickup details saved.</p>}
      <button disabled={busy}>Save supplier details</button>
    </form>
    <form className="panel" onSubmit={async e => {
      e.preventDefault();
      const data = new FormData(e.currentTarget);
      setPwdError(""); setBusy(true);
      try {
        const result = await post<Result>("/api/auth/password", Object.fromEntries(data));
        update(result.actor, result.recovery);
      } catch (e: any) { setPwdError(e.message); }
      finally { setBusy(false); }
    }}>
      <h2>Account security</h2>
      <p>{actor.name} · {actor.email}</p>
      <Password login name="current" label="Current password" />
      <Password label="New password" />
      <small>Changing your password signs out your other devices and replaces your recovery code.</small>
      {pwdError && <p role="alert">{pwdError}</p>}
      <button disabled={busy}>Change password</button>
    </form>
  </div>;
}

type Candidate = { own: boolean; id: number; business: string; email: string; area: string; phone: string; pickup: string };
export function Approvals({ onApproved }: { onApproved: () => void }) {
  const [rows, setRows] = useState<Candidate[]>();
  const [error, setError] = useState("");
  const load = () => get<Candidate[]>("/api/approvals").then(r => { setRows(r); setError(""); }).catch(e => setError(e.message));
  useEffect(() => { load(); }, []);
  return <section className="panel reviewer">
    <div className="between"><h2>Supplier approvals</h2><button className="quiet" onClick={load}>Refresh</button></div>
    {error && <p role="alert">{error}</p>}
    {rows?.length === 0 && <p>No supplier applications waiting for review.</p>}
    {rows?.map(r => <div className="review-row" key={r.id}>
      <b>{r.business} · {r.area}</b>
      <p>{r.email} · {r.phone} · {r.pickup}</p>
      <button onClick={async () => {
        const question = r.own
          ? "Confirm your factory’s phone and pickup address? This self-approval will be logged."
          : "Have you independently verified this business, phone and pickup address?";
        if (!confirm(question)) return;
        try {
          await post("/api/members/" + r.id + "/vouch", { pickup: r.pickup, phone: r.phone, self_approve: r.own });
          if (r.own) onApproved();
          await load();
        } catch (e: any) { setError(e.message); }
      }}>{r.own ? "Approve my factory" : "Approve supplier"}</button>
    </div>)}
  </section>;
}
