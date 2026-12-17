import { useEffect, useState } from "react";
import { get } from "./api";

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
  return x == null ? "No data" : `${Math.round(x * 100)}%`;
}

export default function Dashboard() {
  const [m, setM] = useState<any>(null);
  const [unmet, setUnmet] = useState<any[]>([]);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    Promise.all([get("/api/dashboard/metrics"), get("/api/dashboard/unmet")]).then(([a, b]) => {
      if (active) { setM(a); setUnmet(b); }
    }).catch(e => setError(e.message));
    return () => { active = false; };
  }, []);
  if (error) return <p role="alert">{error}</p>;
  if (!m) return <p className="loading">Loading cluster data</p>;
  const maxUnmet = Math.max(1, ...unmet.map((u) => u.count));

  return (
    <div className="dash">
      <section className="dash-lead">
        <h2>
          {m.median_first_yes_min ?? "-"} min to the first yes, {m.median_to_part_h ?? "-"} h to the part in hand.
        </h2>
        <p>
          Nagpur network medians · {m.requests} requests sent
        </p>
      </section>

      <section className="figures" aria-label="Cluster figures">
        <div>
          <b>{rupees(m.rs_saved)}</b>
          <span>potential avoided cost</span>
        </div>
        <div>
          <b>{pct(m.acceptance_rate)}</b>
          <span>Acceptance rate</span>
        </div>
        <div>
          <b>{pct(m.delivery_rate)}</b>
          <span>Delivery rate</span>
        </div>
        <div>
          <b>{m.fresh_30d_pct ?? "-"}%</b>
          <span>of {m.stock_lines} stock lines confirmed in the last 30 days</span>
        </div>
      </section>

      <div className="dash-grid">
        <section className="pool">
          <h2>Unmet demand</h2>
          <p className="sub">Unfilled searches by part.</p>
          <ol>
            {unmet.map((u) => (
              <li key={u.spec_id}>
                <span className="pool-name">{u.label} · {u.risk} risk</span>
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
        </section>
      </div>
    </div>
  );
}
