import { useEffect, useRef, useState } from "react";
import { get, simDate, simTime } from "./api";
import "./dashboard.css";

const FAMILY: Record<string, string> = {
  "BRG-DGBB": "Ball bearings", "SEAL-RSS": "Oil seals", VBELT: "V-belts", CHAIN: "Roller chain",
};
const TYPES: [string, string, string][] = [
  ["factory", "factory", "factories"], ["dealer", "dealer", "dealers"],
  ["repair", "repair shop", "repair shops"], ["association", "association", "associations"],
];

type Week = { week: string; filled: number; unfilled: number; open: number };
type Area = { area: string; x: number; y: number; members: number; suppliers: number; requests: number };

const plural = (n: number, one: string, many = one + "s") => `${n.toLocaleString("en-IN")} ${n === 1 ? one : many}`;
const pct = (x: number | null) => (x == null ? "No data" : `${Math.round(x * 100)}%`);
const day = (iso: string) => new Date(iso + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short" });

function rupees(n: number) {
  if (n >= 1e7) return `Rs ${(n / 1e7).toFixed(2)} crore`;
  if (n >= 1e5) return `Rs ${(n / 1e5).toFixed(1)} lakh`;
  return `Rs ${Math.round(n).toLocaleString("en-IN")}`;
}

function duration(min: number | null) {
  if (min == null) return null;
  if (min < 1) return "under a minute";
  if (min < 60) return `${Math.round(min)} min`;
  const h = Math.floor(min / 60), m = Math.round(min % 60);
  return m ? `${h} h ${m} min` : `${h} h`;
}

function Weekly({ weeks }: { weeks: Week[] }) {
  const [hover, setHover] = useState<number | null>(null);
  const plot = useRef<HTMLDivElement>(null);
  // On narrow screens the plot scrolls sideways; open it at the latest weeks.
  useEffect(() => { if (plot.current) plot.current.scrollLeft = plot.current.scrollWidth; }, [weeks.length]);
  const total = (w: Week) => w.filled + w.unfilled + w.open;
  const max = Math.max(4, ...weeks.map(total));
  const step = max <= 8 ? 2 : max <= 20 ? 5 : 10;
  const top = Math.ceil(max / step) * step;
  const ticks = Array.from({ length: top / step + 1 }, (_, i) => i * step);
  const W = 640, H = 220, L = 28, B = 24, bw = (W - L) / weeks.length;
  const y = (v: number) => H - B - (v / top) * (H - B - 8);
  const tip = hover == null ? null : weeks[hover];
  return <div className="db-chart">
    <ul className="db-legend" aria-label="Legend">
      <li><i className="k-filled" />Got the part</li>
      <li><i className="k-unfilled" />Not filled</li>
      <li><i className="k-open" />In progress</li>
    </ul>
    <div className="db-plot" ref={plot}>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Requests per week, split by outcome">
        {ticks.map(t => <g key={t}>
          <line x1={L} x2={W} y1={y(t)} y2={y(t)} className={t ? "grid" : "base"} />
          <text x={L - 8} y={y(t) + 4} className="tick" textAnchor="end">{t}</text>
        </g>)}
        {weeks.map((w, i) => {
          const x = L + i * bw + bw * 0.22, width = bw * 0.56;
          let acc = 0;
          const seg = (v: number, cls: string) => {
            if (!v) return null;
            const y0 = y(acc), y1 = y(acc + v);
            acc += v;
            return <rect key={cls} className={cls} x={x} width={width} y={y1} height={Math.max(0, y0 - y1 - (acc < total(w) ? 2 : 0))} />;
          };
          return <g key={w.week} className={hover === i ? "bar on" : "bar"} tabIndex={0}
            onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)}
            onFocus={() => setHover(i)} onBlur={() => setHover(null)}
            aria-label={`Week of ${day(w.week)}: ${w.filled} got the part, ${w.unfilled} not filled, ${w.open} in progress`}>
            <rect className="hit" x={L + i * bw} width={bw} y={0} height={H - B} />
            {seg(w.filled, "filled")}{seg(w.unfilled, "unfilled")}{seg(w.open, "open")}
            <text x={L + i * bw + bw / 2} y={H - 6} className="tick" textAnchor="middle">{day(w.week)}</text>
          </g>;
        })}
      </svg>
      {tip && <div className="db-tip" style={{ left: `${((L + (hover! + 0.5) * bw) / W) * 100}%` }}>
        <b>Week of {day(tip.week)}</b>
        <span><i className="k-filled" />{tip.filled} got the part</span>
        <span><i className="k-unfilled" />{tip.unfilled} not filled</span>
        {!!tip.open && <span><i className="k-open" />{tip.open} in progress</span>}
      </div>}
    </div>
    <details className="db-table">
      <summary>Show as table</summary>
      <table>
        <thead><tr><th scope="col">Week of</th><th scope="col">Got the part</th><th scope="col">Not filled</th><th scope="col">In progress</th></tr></thead>
        <tbody>{weeks.map(w => <tr key={w.week}><td>{day(w.week)}</td><td>{w.filled}</td><td>{w.unfilled}</td><td>{w.open}</td></tr>)}</tbody>
      </table>
    </details>
  </div>;
}

function AreaMap({ areas, map }: { areas: Area[]; map: { src: string; width: number; height: number; credit: string } }) {
  const most = Math.max(1, ...areas.map(a => a.members));
  return <figure className="db-map">
    <img src={map.src} width={map.width} height={map.height} alt="Map of the Nagpur industrial areas" />
    {areas.map(a => {
      const size = 10 + 14 * Math.sqrt(a.members / most);
      return <span key={a.area} className="db-pin" style={{ left: a.x + "%", top: a.y + "%" }}>
        <i style={{ width: size, height: size }} aria-hidden="true" />
        <b>{a.area}<em>{a.members}</em></b>
      </span>;
    })}
  </figure>;
}

export default function Dashboard() {
  const [m, setM] = useState<any>(null);
  const [unmet, setUnmet] = useState<any[]>([]);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    const load = () => Promise.all([get("/api/dashboard/metrics"), get("/api/dashboard/unmet")]).then(([a, b]) => {
      if (active) { setM(a); setUnmet(b); setError(""); }
    }).catch(e => { if (active) setError(e.message); });
    load();
    const timer = setInterval(load, 15000);
    return () => { active = false; clearInterval(timer); };
  }, []);
  if (error && !m) return <p role="alert">{error}</p>;
  if (!m) return <p className="loading">Loading cluster data</p>;
  const maxUnmet = Math.max(1, ...unmet.map(u => u.count));
  const firstYes = duration(m.median_first_yes_min), toPart = duration(m.median_to_part_min);
  const members = TYPES.filter(([k]) => m.members_by_type[k]).map(([k, one, many]) => plural(m.members_by_type[k], one, many));
  const since = m.weekly.find((w: Week) => w.filled + w.unfilled + w.open)?.week;

  return <article className="dash">
    <header className="db-head">
      <h2>Cluster performance</h2>
      <p>{m.requests ? plural(m.requests, "request") + " sent" : "No requests yet"}{since ? ` since ${day(since)}` : ""}
        {m.open ? `, ${m.open} in progress` : ""}. Cluster time {simDate(m.clock.now)}, {simTime(m.clock.now)} IST.</p>
    </header>

    <p className="db-lead">{firstYes && toPart ?
      <>First yes in a median <strong>{firstYes}</strong>. Part in hand in <strong>{toPart}</strong>.</> :
      "No requests have finished yet. Medians appear after the first delivery."}</p>

    <dl className="db-figures">
      <div><dt>Potential downtime cost avoided</dt><dd>{rupees(m.rs_saved)}</dd></div>
      <div><dt>Line hours saved</dt><dd>{Math.round(m.hours_saved).toLocaleString("en-IN")} h</dd></div>
      <div><dt>Requests with an accepted offer</dt><dd>{pct(m.acceptance_rate)}</dd></div>
      <div><dt>Requests delivered</dt><dd>{pct(m.delivery_rate)}</dd></div>
      <div><dt>Stock confirmed in 30 days, of {plural(m.stock_lines, "line")}</dt>
        <dd>{m.fresh_30d_pct == null ? "No data" : `${Math.round(m.fresh_30d_pct)}%`}</dd></div>
    </dl>

    <div className="db-row db-row-a">
      <section>
        <h3>Requests per week</h3>
        {m.requests ? <Weekly weeks={m.weekly} /> :
          <p className="db-empty">No requests yet. Weekly outcomes appear here after the first search.</p>}
      </section>
      <section>
        <h3>Fill rate by part family</h3>
        {m.by_family.length ? <ul className="db-meters">{m.by_family.map((f: any) => {
          const rate = Math.round((100 * f.filled) / Math.max(1, f.requests));
          return <li key={f.family}>
            <span>{FAMILY[f.family] ?? f.family}</span>
            <small>{plural(f.requests, "request")}</small>
            <b>{rate}%</b>
            <span className="db-track" aria-hidden="true"><span style={{ width: rate + "%" }} /></span>
          </li>;
        })}</ul> : <p className="db-empty">Fill rates appear once requests finish.</p>}
      </section>
    </div>

    <div className="db-row db-row-b">
      <section>
        <h3>Members by industrial area</h3>
        <AreaMap areas={m.areas} map={m.map} />
        <p className="db-credit">Map <a target="_blank" rel="noreferrer" href="https://www.openstreetmap.org/copyright">{m.map.credit}</a></p>
      </section>
      <section>
        <table className="db-areas">
          <thead><tr><th scope="col">Area</th><th scope="col">Members</th><th scope="col">Approved suppliers</th><th scope="col">Requests</th></tr></thead>
          <tbody>{m.areas.map((a: Area) => <tr key={a.area}>
            <th scope="row">{a.area}</th><td>{a.members}</td><td>{a.suppliers}</td><td>{a.requests}</td>
          </tr>)}</tbody>
        </table>
        <p className="db-note">{members.length ? members.join(", ") + "." : "No members yet."} Square size follows the member count.
          Markers show area centres, never business locations.</p>
      </section>
    </div>

    <div className="db-row db-row-c">
      <section>
        <h3>Parts nobody nearby had</h3>
        <p className="db-note">Each search went unanswered and the line waited on the usual supplier. Repeat gaps are
          the case for a shared spares pool held by the association.</p>
      </section>
      <section>
        {unmet.length ? <ol className="db-unmet">{unmet.map(u => <li key={u.spec_id}>
          <span>{u.label}</span>
          <b>{u.count}×</b>
          <span className="db-track unmet" aria-hidden="true"><span style={{ width: `${(u.count / maxUnmet) * 100}%` }} /></span>
          <small>{u.risk} supply risk</small>
        </li>)}</ol> : <p className="db-empty">No unfilled searches yet. Parts that nobody nearby holds will be listed here,
          as the case for a shared spares pool.</p>}
      </section>
    </div>
  </article>;
}
