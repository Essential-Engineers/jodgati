import { useEffect, useState } from "react";
import Account, { Approvals, SupplierStatus } from "./Account";
import Auth, { type Result } from "./Auth";
import Dashboard from "./Dashboard";
import Stores from "./Stores";
import Live, { Inbox } from "./Live";
import { Bearing, Icon } from "./Icons";
import { ApiError, get, post } from "./api";
import useInbox from "./useInbox";

const pages = {
  live: "Find a part", inbox: "Supplier inbox", stores: "Inventory", account: "Account", review: "Review",
};
export type Session = {
  user_id: number; member_id: number; roles: string[]; name: string; email: string;
  business: string; business_type: string; area: string; approved: boolean; pickup: string;
  phone: string; prep_min: number; always_open: boolean;
};

export default function App() {
  const [actor, setActor] = useState<Session | null>();
  const [backup, setBackup] = useState<Result>();
  const [page, setPage] = useState(location.hash.slice(1));
  const [lang, setLang] = useState("en");
  const [error, setError] = useState("");
  const [returning, setReturning] = useState(false);
  function signedIn(next: Session, recovery?: string) {
    setActor(next);
    setError("");
    setBackup(recovery ? { actor: next, recovery } : undefined);
  }
  function signedOut() {
    setActor(null);
    setBackup(undefined);
    setReturning(true);
    setError("");
    location.hash = "";
  }
  useEffect(() => {
    let active = true;
    get<Session>("/api/auth/me").then(s => { if (active) setActor(s); }).catch(e => {
      if (!active) return;
      if (e instanceof ApiError && e.status === 401) setActor(null);
      else setError("Unable to reach Jodgati. Check your connection and try again.");
    });
    const on = () => { setPage(location.hash.slice(1)); window.scrollTo(0, 0); };
    window.addEventListener("hashchange", on);
    window.addEventListener("expired", signedOut);
    return () => {
      active = false;
      window.removeEventListener("hashchange", on);
      window.removeEventListener("expired", signedOut);
    };
  }, []);
  useEffect(() => {
    if (!actor || backup) return;
    let active = true;
    const sync = () => get<Session>("/api/auth/me").then(next => {
      if (active) { setActor(next); setError(""); }
    }).catch(e => {
      if (!active) return;
      if (e instanceof ApiError && e.status === 401) signedOut();
      else setError("Connection interrupted. Retrying…");
    });
    const timer = setInterval(sync, 30000);
    window.addEventListener("focus", sync);
    return () => { active = false; clearInterval(timer); window.removeEventListener("focus", sync); };
  }, [actor?.user_id, backup]);
  const inbox = useInbox(backup ? undefined : actor?.user_id);
  const alert = inbox.data?.alerts[0];
  const hold = inbox.data?.holds[0];
  const item = alert?.emergency ? alert : hold || alert;
  if (actor === undefined) return <div className="loading">{error ?
    <><p role="alert">{error}</p><button onClick={() => location.reload()}>Retry</button></> : "Opening Jodgati…"}</div>;
  if (!actor || backup) return <Auth start={returning ? "login" : "register"} backup={backup} signedIn={signedIn} />;
  const nav = ["live", "inbox", "stores", "account", ...(actor.roles.includes("admin") ? ["review"] : [])];
  const active = (nav.includes(page) ? page : "live") as keyof typeof pages;
  return <div className="shell" key={actor.user_id}>
    <header className="mast"><div className="wrap mast-inner">
      <a className="wordmark" href="#live"><Bearing />Jodgati</a>
      <nav>{nav.map(id => <a key={id} href={"#" + id} aria-current={active === id ? "page" : undefined}>
        {pages[id as keyof typeof pages]}
        {id === "inbox" && inbox.count > 0 && <span className="inbox-count">{inbox.count}</span>}</a>)}</nav>
      <div className="tools">
        {active === "live" && <label className="lang"><Icon name="globe" />
          <select aria-label="Request language" value={lang} onChange={e => setLang(e.target.value)}>
            <option value="en">EN</option><option value="hi">हिंदी</option><option value="mr">मराठी</option>
          </select></label>}
        <button className="quiet" onClick={async () => {
          try { await post("/api/auth/logout"); signedOut(); }
          catch { setError("Could not sign out. Check your connection and try again."); }
        }}>Sign out</button>
      </div>
    </div></header>
    <main className="wrap">
      <div aria-live="polite" aria-atomic="true">
        {inbox.error && <p role="alert">{inbox.error}</p>}
        {active !== "inbox" && item && <a href="#inbox" className={"inbox-banner" + (alert?.emergency ? " urgent" : "")}>
          <strong>{alert?.emergency ? "Emergency · Line stopped" : hold ? "Pickup to verify" : "Part requested"}</strong>
          <span>{item.part} × {item.qty} · {"area" in item ? item.area : item.buyer}</span>
          <b>Open inbox →</b>
        </a>}
      </div>
      <div className="page-title"><h1>{pages[active]}</h1><span className="business">{actor.business} · {actor.area}</span></div>
      {error && <p role="alert">{error}</p>}
      {active === "live" && <Live actor={actor} lang={lang} />}
      {active === "inbox" && <><SupplierStatus actor={actor} />
        <Inbox user={actor.user_id} data={inbox.data} load={inbox.reload} /></>}
      {active === "stores" && <><SupplierStatus actor={actor} /><Stores actor={actor} /></>}
      {active === "account" && <Account actor={actor} update={signedIn} />}
      {active === "review" && <div className="review-page"><Approvals onApproved={() => setActor(current => current?.user_id === actor.user_id ? { ...current, approved: true } : current)} /><Dashboard /></div>}
    </main>
  </div>;
}
