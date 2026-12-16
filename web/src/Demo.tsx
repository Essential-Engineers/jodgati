import { useEffect, useState } from "react";
import { get, post, simDay, simTime } from "./api";
import Phone from "./Phone";
import Radar, { code } from "./Radar";

const EVENT_TEXT: Record<string, (p: any) => string> = {
  IDENTIFIED: () => "Part confirmed by the requester",
  BROADCASTING: () => "Search started",
  WAVE_1: (p) => (p.asked ? `Round 1: asked ${p.asked} exact holders within 15 km` : "Round 1: no exact holder open within 15 km"),
  WAVE_2: (p) => `Round 2: asked ${p.asked} (equivalents, dealers, further away)`,
  WAVE_3: (p) => `Round 3: asked ${p.asked} repair shops`,
  OFF_HOURS_ROUTING: () => "Outside working hours: 24x7 plants asked first",
  OFFERED: () => "Offer received",
  ACCEPTED: () => "Offer accepted. Pickup, approval and challan started",
  IN_TRANSIT: () => "Part picked up",
  DELIVERED: () => "Part received",
  CLOSED: (p) => `Line restarted. Downtime saved ${Math.round(p.hours_saved ?? 0)} h`,
  UNFILLED: () => "Nobody nearby had it. Logged as unmet demand",
  CANCELLED: () => "Request cancelled",
};

const TASK_TEXT: Record<string, string> = { pickup: "Pickup", approval: "Release approval", challan: "Delivery challan" };

export default function Demo() {
  const [personas, setPersonas] = useState<any[]>([]);
  const [members, setMembers] = useState<any[]>([]);
  const [phones, setPhones] = useState<number[]>([]);
  const [req, setReq] = useState<any>(null);
  const [clock, setClock] = useState<any>(null);
  const [resetting, setResetting] = useState(false);

  async function loadStatic() {
    const [ps, ms] = await Promise.all([get("/api/sim/personas"), get("/api/members")]);
    setPersonas(ps);
    setMembers(ms);
    const pick = (needle: string, fallback: number) => ps.find((p: any) => p.name.includes(needle))?.id ?? fallback;
    setPhones((cur) => (cur.length ? cur : [pick("H-07", 1), pick("H-12", 2), pick("D-1", 4)]));
  }

  async function loadReq() {
    try {
      const list = await get("/api/requests?limit=1&live=true");
      const c = await get("/api/admin/clock");
      setClock(c);
      setReq(list.length ? await get(`/api/requests/${list[0].id}`) : null);
    } catch {
      /* ignore while server restarts */
    }
  }

  useEffect(() => {
    loadStatic();
    loadReq();
    const t = setInterval(loadReq, 1500);
    return () => clearInterval(t);
  }, []);

  async function advance(min: number) {
    setClock(await post("/api/admin/clock", { advance_min: min }));
    loadReq();
  }

  async function jump(to: string) {
    setClock(await post("/api/admin/clock", { jump: to }));
    loadReq();
  }

  async function reset() {
    setResetting(true);
    await post("/api/admin/seed");
    setReq(null);
    setPhones([]);
    await loadStatic();
    setResetting(false);
  }

  const roles = ["Requester", "Neighbour factory", "Dealer"];
  const tasks = req?.deal?.tasks ?? [];

  return (
    <div className="demo">
      <div className="controls">
        <div className="clock" aria-live="polite">
          <span className="clock-label">Cluster time</span>
          <span className="clock-time">{clock ? `${simDay(clock.now)} ${simTime(clock.now)}` : "--:--"}</span>
          {clock?.offset_min ? <span className="clock-skew">simulated</span> : null}
        </div>
        <button onClick={() => advance(10)}>Skip 10 min</button>
        <button onClick={() => advance(60)}>Skip 1 hour</button>
        <button className="quiet" onClick={() => jump("sunday_night")}>Sunday 22:00</button>
        <button className="quiet" onClick={() => jump("work")}>Working morning</button>
        <button className="quiet" onClick={reset} disabled={resetting}>
          {resetting ? "Resetting" : "Reset demo data"}
        </button>
        <p className="hint">
          Try on the first phone: <kbd>6205 2rs c3 urgent</kbd>, <kbd>६२०५ बेयरिंग ४ नग</kbd> or <kbd>/vernier</kbd>
        </p>
      </div>

      <div className="stage">
        <div className="phones">
          {phones.map((uid, i) => (
            <Phone
              key={i}
              role={roles[i]}
              personas={personas}
              userId={uid}
              onUser={(id) => setPhones((p) => p.map((x, j) => (j === i ? id : x)))}
            />
          ))}
        </div>

        <aside className="trace">
          <div className="trace-head">
            {req ? (
              <>
                <h2>{req.label}</h2>
                <p>
                  x{req.qty} for {code(req.requester ?? "")}, {req.status.replace("_", " ").toLowerCase()}. Asked{" "}
                  {req.asked}, {req.yes} said yes.
                </p>
              </>
            ) : (
              <h2>No request yet</h2>
            )}
          </div>
          <Radar
            members={members}
            requesterId={req?.requester_member_id}
            broadcasts={req?.broadcasts ?? []}
            wave={req?.wave ?? 0}
          />
          <ul className="legend" aria-label="Legend">
            <li><i className="lg asked" />Asked, waiting</li>
            <li><i className="lg yes" />Has it</li>
            <li><i className="lg no" />Doesn't have</li>
            <li><i className="lg shape-dealer" />Dealer</li>
            <li><i className="lg shape-repair" />Repair shop</li>
          </ul>
          {tasks.length > 0 && (
            <div className="tracks">
              {tasks.map((t: any) => (
                <div key={t.kind} className={`track ${t.status}`}>
                  <span>{TASK_TEXT[t.kind]}</span>
                  <b>{t.status}</b>
                  <time>started {simTime(t.started_at)}</time>
                </div>
              ))}
            </div>
          )}
          {req && (
            <ol className="timeline">
              {req.timeline.map((e: any, i: number) => (
                <li key={i}>
                  <time>{simTime(e.at)}</time>
                  <span>{(EVENT_TEXT[e.type] ?? (() => e.type))(e.payload)}</span>
                </li>
              ))}
            </ol>
          )}
        </aside>
      </div>
    </div>
  );
}
