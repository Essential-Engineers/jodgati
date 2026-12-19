import { useEffect, useState } from "react";
import type { Session } from "./App";
import type useInbox from "./useInbox";
import type { Alert } from "./useInbox";
import { get, post, simDate, simTime } from "./api";
import Network, { mapsLink } from "./Network";
import Search, { formatRs } from "./Search";

const terminal = ["CLOSED", "UNFILLED", "CANCELLED", "EXPIRED"];
const words = {
  en: ["Confirm and send", "Reserve", "Verify pickup", "Received", "Line restarted", "New request", "Cancel request"],
  hi: ["पुष्टि करके भेजें", "आरक्षित करें", "पिकअप सत्यापित करें", "मिल गया", "लाइन शुरू हुई", "नया अनुरोध", "रद्द करें"],
  mr: ["पुष्टी करून पाठवा", "राखीव ठेवा", "पिकअप तपासा", "मिळाले", "लाइन सुरू झाली", "नवीन विनंती", "रद्द करा"],
};

function Pickup({ id, user, done, label }: { id: number; user: number; done: () => void; label: string }) {
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  return <form className="verify" onSubmit={async e => {
    e.preventDefault();
    try {
      await post("/api/deals/" + id + "/picked", { user_id: user, code });
      setCode("");
      done();
    } catch (e: any) { setError(e.message); }
  }}>
    <label>Supplier pickup check<input inputMode="numeric" value={code} required pattern="[0-9]{6}"
      placeholder="6-digit code" maxLength={6} autoComplete="off" onChange={e => setCode(e.target.value)} /></label>
    <button>{label}</button>
    {error && <p role="alert">{error}</p>}
  </form>;
}

function Reply({ user, alert, done }: { user: number; alert: Alert; done: () => void }) {
  const [error, setError] = useState("");
  async function reply(kind: string) {
    try {
      const r = await post(`/api/broadcasts/${alert.id}/reply`, { kind, user_id: user });
      if (r.outcome === "needs_verification") setError("No verified stock line. Check the marking.");
      done();
    } catch (e: any) { setError(e.message); }
  }
  return <div className="supplier">
    <strong>{alert.emergency && <span className="urgent-label">Emergency · Line stopped</span>} Request #{alert.request_id}</strong>
    <p>{alert.part} × {alert.qty} · {alert.area}</p>
    <small>Needed by {simDate(alert.deadline)}, {simTime(alert.deadline)} IST</small>
    {alert.can_share && <p>Offer surplus stock to help restart this line. Agree terms directly before pickup. Stock leaves inventory when you verify collection.</p>}
    <div className="actions">
      {alert.can_share && <button onClick={() => reply("share")}>Share spare</button>}
      <button className={alert.can_share ? "quiet" : ""} onClick={() => reply("have")}>{alert.can_share ? "Offer for sale" : "Have it"}</button>
      <button className="quiet" onClick={() => reply("no")}>Don’t have</button>
    </div>
    {error && <p role="alert">{error}</p>}
  </div>;
}

export function Inbox({ user, data, load }: {
  user: number; data: ReturnType<typeof useInbox>["data"]; load: () => void;
}) {
  const alerts = data?.alerts;
  return <div className="panel">
    {!data && <p>Checking requests…</p>}
    {alerts?.map(a => <Reply key={a.id} user={user} alert={a} done={load} />)}
    {data?.holds.map(d => <div key={d.id} className="supplier">
      {d.type === "share" && <small>Factory share · Pickup pending</small>}
      <strong>{d.part} × {d.qty} · {d.buyer}</strong>
      <p>Reserved until {simDate(d.expires)}, {simTime(d.expires)} IST. Ask the collector for the code.</p>
      <Pickup id={d.id} user={user} done={load}
      label={`Verify pickup #${d.request_id}`} /></div>)}
    {data && !alerts?.length && !data.holds.length && <p>Waiting for a nearby request.</p>}
  </div>;
}

function Offer({ item, first, reserve }: { item: any; first: boolean; reserve: (late: boolean) => void }) {
  const [ack, setAck] = useState(false);
  return <div className="offer">
    <b>{item.pending ? "Tentative · Approval pending" : item.name}</b>
    {item.type === "share" && <p>Factory share · Agree terms with the factory before pickup.</p>}
    {first && <strong>{item.late ? "Fastest available, misses deadline" : "Fastest confirmed offer"}</strong>}
    <p>Exact · {item.evidence} × {item.quantity}</p>
    <p>{item.prep} min preparation + {item.travel} min travel {item.pending && `+ ${item.approval} min approval`}</p>
    <p><b>{item.eta} min · {simTime(item.arrival)} IST</b> · {item.late ? `${item.late_min} min late` : "Within deadline"}</p>
    <small>Estimated from industrial-area centres · {item.km ? item.km + " km straight-line distance" : "same area"}</small>
    {!item.pending && <>
      {item.late && <label className="ack"><input type="checkbox" checked={ack} onChange={e => setAck(e.target.checked)} />
        I accept the late arrival</label>}
      <button disabled={item.late && !ack} onClick={() => reserve(item.late && ack)}>Reserve {item.quantity} units</button>
    </>}
  </div>;
}

export default function Live({ actor, lang }: { actor: Session; lang: string }) {
  const [loading, setLoading] = useState(true);
  const [id, setId] = useState<number>();
  const [req, setReq] = useState<any>();
  const [history, setHistory] = useState<any[]>([]);
  const [initial, setInitial] = useState<any>();
  const [now, setNow] = useState("");
  const [key, setKey] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const t = words[lang as keyof typeof words];
  const user = actor.user_id;
  const requests = "/api/requests?limit=50&user_id=" + user;
  useEffect(() => {
    let active = true;
    get(requests).then(rows => {
      if (!active) return;
      setHistory(rows);
      const open = rows.find((row: any) => !terminal.includes(row.status));
      if (open) setId(open.id);
      else setLoading(false);
    }).catch(e => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [requests]);
  useEffect(() => {
    if (!req) return;
    setHistory(rows => [req, ...rows.filter(row => row.id !== req.id)].sort((a, b) => b.id - a.id).slice(0, 50));
  }, [req?.id, req?.status]);
  const path = "/api/requests/" + id;
  const refresh = async () => {
    if (!id) return;
    const r = await get(path);
    setReq(r);
    setNow(r.now);
  };
  useEffect(() => {
    if (!id || busy || terminal.includes(req?.status)) return;
    let active = true;
    const read = async () => {
      try {
        const r = await get(path);
        if (active) { setReq(r); setNow(r.now); setLoading(false); }
      } catch (e: any) { if (active) setError(e.message); }
    };
    read();
    const timer = setInterval(read, 3000);
    return () => { active = false; clearInterval(timer); };
  }, [id, busy, req?.status]);
  async function action(url: string, body: any = {}, edit = false) {
    setBusy(true);
    setError("");
    try {
      const r = await post(url, body);
      if (r.code) setKey(r.code);
      if (edit) { setInitial(req); reset(); }
      else await refresh();
    } catch (e: any) { setError(e.message); }
    finally { setBusy(false); }
  }
  function reset() {
    setReq(null);
    setId(undefined);
    setKey("");
    setError("");
  }
  const state = req?.status;
  const open = ["BROADCASTING", "OFFERED"].includes(state);
  const seconds = req?.stopped ? Math.max(0, (Date.parse((req.closed || now) + "Z") - Date.parse(req.stopped + "Z")) / 1000) : 0;
  const deal = req?.deal;
  const step = (name: string) => action(`/api/deals/${deal.id}/${name}`, { user_id: user });
  return <>
    {error && <p role="alert">{error}</p>}
    {!!history.length && <label className="history">Recent requests
      <select value={id || ""} disabled={busy || loading} onChange={e => {
        const next = Number(e.currentTarget.value);
        setInitial(null);
        reset();
        if (next) setId(next);
      }}>
        <option value="">New request</option>
        {history.map(row => <option key={row.id} value={row.id}>
          #{row.id} · {row.marking} × {row.qty} · {simDate(row.created_at)} · {row.status.toLowerCase().replaceAll("_", " ")}
        </option>)}
      </select>
    </label>}
    <div className="live-layout">
      {loading || (id && !req) ? <section className="panel">{error ?
        <button onClick={() => location.reload()}>Retry</button> : "Checking your requests…"}</section> :
        !req ? <Search user={user} lang={lang} created={setId} initial={initial} /> :
        <section className="panel progress">
          <h2>{req.marking || req.label} × {req.qty}</h2>
          <p>{req.deadline ? "Needed by " + simTime(req.deadline) + " IST" : `${req.budget} minutes from sending`}</p>
          {req.stopped && <div className="cost">
            <b>{state === "CLOSED" ? "Outage cost" : "Line stopped"} · {Math.floor(seconds / 60)}m {Math.floor(seconds % 60)}s</b>
            <strong>{formatRs(seconds * req.hourly_rate / 3600)}</strong>
            <small>{formatRs(req.hourly_rate)} / hour · Assumed outage {req.baseline} h</small>
          </div>}
          <fieldset disabled={busy}>
            {state === "IDENTIFIED" && <>
              <h3>Confirm the replacement part</h3>
              <p>{req.label}</p>
              <p>Check the code, dimensions and grade against the original part. Suppliers will see the marking, quantity and area.</p>
              <button className="primary" onClick={() => action(path + "/confirm")}>{t[0]}</button>
              <button className="quiet" onClick={() => action(path + "/cancel", { user_id: user, kind: "cancel" }, true)}>Edit details</button>
              <button className="quiet" onClick={() => action(path + "/cancel", { user_id: user, kind: "cancel" })}>Discard</button>
            </>}
            {open && <>
              <h3>{req.asked ? "Contacted " + req.asked + " suppliers" : "No matching suppliers found"}</h3>
              {!req.asked && <p>{req.urgency === "line_down"
                ? "No match yet. We’ll alert newly eligible businesses until the deadline."
                : "No eligible stock was listed. Retry when new stock is available."}</p>}
              {!!req.asked && !req.offers.confirmed.length && <p>Waiting for a confirmed offer.</p>}
              {req.offers.confirmed.map((o: any, i: number) =>
                <Offer key={o.id} item={o} first={!i} reserve={ack => action(path + "/accept", { offer_id: o.id, acknowledge: ack })} />)}
              {req.offers.pending.map((o: any) => <Offer key={o.id} item={o} first={false} reserve={() => {}} />)}
            </>}
            {state === "ACCEPTED" && <>
              <h3>{req.qty} reserved · {deal.holder}</h3>
              {deal.type === "share" && <p>Factory share · Confirm the handover terms with the factory.</p>}
              <p>{deal.pickup}, {deal.area} · <a href={"tel:" + deal.phone}>{deal.phone}</a></p>
              <a className="map-link" target="_blank" rel="noreferrer" href={mapsLink(deal.pickup + ", " + deal.area)}>Open pickup in Google Maps</a>
              <p>Collect by {simDate(deal.expires)}, {simTime(deal.expires)} IST. Share the code at pickup.</p>
              {key && <output className="pickup">{key}</output>}
              <small>{key ? "Valid for 15 minutes. A new code replaces the old one." : "Generate a new code if you no longer have the original."}</small>
              <button className="quiet" onClick={() => step("regenerate")}>Regenerate code</button>

            </>}
            {state === "IN_TRANSIT" && <><h3>Pickup verified · In transit</h3>
              <button className="primary" onClick={() => step("delivered")}>{t[3]}</button></>}
            {state === "DELIVERED" && <><h3>Delivery confirmed</h3>
              <button className="primary" onClick={() => step("restarted")}>{req.stopped ? t[4] : "Close request"}</button></>}
            {state === "CLOSED" && <div className="success"><h3>{req.stopped ? t[4] : "Request closed"}</h3>
              {req.stopped && <><b>{formatRs(req.rs_saved)} potential avoided cost</b>
                <p>{req.hours_saved.toFixed(2)} h avoided against the {req.baseline} h assumption.</p></>}</div>}
            {state === "UNFILLED" && <p>No confirmed offer by the deadline. The search is logged as unmet demand. Try a longer window or contact your usual supplier.</p>}
            {state === "CANCELLED" && <p>Request cancelled.</p>}
            {state === "EXPIRED" && <p>Reservation expired. Stock released.</p>}
            {terminal.includes(state) ? <button className="primary" onClick={() => { setInitial(null); reset(); }}>{t[5]}</button> :
              (open || state === "ACCEPTED") && <button className="quiet" onClick={() =>
                action(path + "/cancel", { user_id: user, kind: "cancel" })}>{t[6]}</button>}
          </fieldset>
        </section>}
      <Network req={req} />
    </div>
  </>;
}
