import { useEffect, useState } from "react";
import { get, post, simDate, simTime } from "./api";
import { code } from "./Radar";

const FAMILY: Record<string, string> = {
  "BRG-DGBB": "Ball bearings",
  "SEAL-RSS": "Oil seals",
  VBELT: "V-belts",
  CHAIN: "Roller chain",
};

const TYPE_LABEL: Record<string, string> = {
  factory: "Factories",
  dealer: "Dealers",
  repair: "Repair shops",
  association: "Association",
};

function rupees(n: number) {
  if (n >= 1e7) return `Rs ${(n / 1e7).toFixed(2)} crore`;
  if (n >= 1e5) return `Rs ${(n / 1e5).toFixed(1)} lakh`;
  return `Rs ${n.toLocaleString("en-IN")}`;
}

function pct(x: number | null) {
  return x == null ? "-" : `${Math.round(x * 100)}%`;
}

export default function Dashboard() {
  const [m, setM] = useState<any>(null);
  const [unmet, setUnmet] = useState<any[]>([]);
  const [events, setEvents] = useState<any[]>([]);
  const [members, setMembers] = useState<any[]>([]);

  async function load() {
    const [a, b, c, d] = await Promise.all([
      get("/api/dashboard/metrics"),
      get("/api/dashboard/unmet"),
      get("/api/dashboard/events?limit=25"),
      get("/api/members"),
    ]);
    setM(a);
    setUnmet(b);
    setEvents(c);
    setMembers(d);
  }

  useEffect(() => {
    load();
    const t = setInterval(load, 4000);
    return () => clearInterval(t);
  }, []);

  if (!m) return <p className="loading">Loading cluster data</p>;
  const maxUnmet = Math.max(1, ...unmet.map((u) => u.count));

  return (
    <div className="dash">
      <section className="dash-lead">
        <h1>
          {m.median_first_yes_min ?? "-"} min to the first yes, {m.median_to_part_h ?? "-"} h to the part in hand.
        </h1>
        <p>
          Median across {m.requests} requests in the cluster. A typical OEM or online order takes 2 to 5 days. Demo
          data: a synthetic cluster, no real companies.
        </p>
      </section>

      <section className="figures" aria-label="Cluster figures">
        <div>
          <b>{rupees(m.rs_saved)}</b>
          <span>downtime cost avoided, from each member's own Rs per hour</span>
        </div>
        <div>
          <b>{Math.round(m.hours_saved).toLocaleString("en-IN")} h</b>
          <span>line hours saved</span>
        </div>
        <div>
          <b>{pct(m.fill_rate)}</b>
          <span>of finished requests got the part ({pct(m.match_rate)} got at least one yes)</span>
        </div>
        <div>
          <b>{m.fresh_30d_pct ?? "-"}%</b>
          <span>of {m.stock_lines} stock lines confirmed in the last 30 days</span>
        </div>
      </section>

      <div className="dash-grid">
        <section className="pool">
          <h2>Parts nobody nearby had</h2>
          <p className="sub">Each one stopped a line and went to the OEM. These are the case for a shared spares pool.</p>
          <ol>
            {unmet.map((u) => (
              <li key={u.spec_id}>
                <span className="pool-name">{u.label}</span>
                <span className="pool-bar" style={{ width: `${(u.count / maxUnmet) * 100}%` }} />
                <span className="pool-count">{u.count}x</span>
              </li>
            ))}
          </ol>
        </section>

        <section className="families">
          <h2>Fill rate by part family</h2>
          <table>
            <thead>
              <tr>
                <th scope="col">Family</th>
                <th scope="col">Requests</th>
                <th scope="col">Filled</th>
              </tr>
            </thead>
            <tbody>
              {m.by_family.map((f: any) => (
                <tr key={f.family}>
                  <td>{FAMILY[f.family] ?? f.family}</td>
                  <td>{f.requests}</td>
                  <td>
                    <span className="meter">
                      <span style={{ width: `${(100 * f.filled) / Math.max(1, f.requests)}%` }} />
                    </span>
                    {Math.round((100 * f.filled) / Math.max(1, f.requests))}%
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <h2>Members</h2>
          <ul className="member-counts">
            {Object.entries(m.members_by_type).map(([k, v]) => (
              <li key={k}>
                <b>{v as number}</b> {TYPE_LABEL[k] ?? k}
              </li>
            ))}
          </ul>
          <ClusterMap members={members} />
          {members.some((x) => !x.vouched && x.type !== "association") && (
            <div className="vouch">
              <h2>Waiting for the association to verify</h2>
              <ul>
                {members
                  .filter((x) => !x.vouched && x.type !== "association")
                  .map((x) => (
                    <li key={x.id}>
                      <span>{x.name}</span>
                      <button onClick={() => post(`/api/members/${x.id}/vouch`).then(load)}>Verify member</button>
                    </li>
                  ))}
              </ul>
            </div>
          )}
        </section>

        <section className="feed">
          <h2>Activity</h2>
          <ol>
            {events.map((e) => (
              <li key={e.id}>
                <time>
                  {simDate(e.at)} {simTime(e.at)}
                </time>
                <span>
                  {e.entity} #{e.entity_id} {e.type.toLowerCase().replace(/_/g, " ")}
                </span>
              </li>
            ))}
          </ol>
        </section>
      </div>
    </div>
  );
}

function ClusterMap({ members }: { members: any[] }) {
  if (!members.length) return null;
  const lats = members.map((m) => m.lat);
  const lons = members.map((m) => m.lon);
  const [minLat, maxLat, minLon, maxLon] = [Math.min(...lats), Math.max(...lats), Math.min(...lons), Math.max(...lons)];
  const W = 320, H = 260, pad = 22;
  const kx = Math.cos((((minLat + maxLat) / 2) * Math.PI) / 180);
  const spanX = (maxLon - minLon) * kx || 1, spanY = maxLat - minLat || 1;
  const sc = Math.min((W - 2 * pad) / spanX, (H - 2 * pad) / spanY);
  const xy = (m: any) => [pad + (m.lon - minLon) * kx * sc, H - pad - (m.lat - minLat) * sc];
  const areas = new Map<string, any[]>();
  members.forEach((m) => areas.set(m.area, [...(areas.get(m.area) ?? []), m]));
  return (
    <svg className="cluster-map" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Members by location">
      {[...areas.entries()].map(([area, ms]) => {
        const pts = ms.map(xy);
        const cx = pts.reduce((a, p) => a + p[0], 0) / pts.length;
        const cy = pts.reduce((a, p) => a + p[1], 0) / pts.length;
        return (
          <text key={area} x={cx} y={cy - 16} textAnchor="middle" className="area-label">
            {area}
          </text>
        );
      })}
      {members.map((m) => {
        const [x, y] = xy(m);
        return (
          <g key={m.id} className={`dot t-${m.type}`} transform={`translate(${x} ${y})`}>
            <title>{`${code(m.name)} ${m.name}`}</title>
            {m.type === "dealer" ? <rect x={-4} y={-4} width={8} height={8} /> : m.type === "repair" ? (
              <polygon points="0,-5 5,4 -5,4" />
            ) : (
              <circle r={4} />
            )}
          </g>
        );
      })}
    </svg>
  );
}
