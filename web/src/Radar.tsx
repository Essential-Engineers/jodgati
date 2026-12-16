type Member = { id: number; name: string; type: string; lat: number; lon: number };
type Bc = { member_id: number; wave: number; reply: string | null; tier: string };

const R = 168; // px radius for MAX_KM
const MAX_KM = 30;
const RINGS = [2, 5, 15, 30];
// square-root scale: spreads out the near neighbours, which matter most
const rad = (km: number) => R * Math.sqrt(Math.min(km, MAX_KM) / MAX_KM);

export function code(name: string): string {
  const m = name.match(/\b([A-Z]-\d+)\b/);
  return m ? m[1] : name.slice(0, 4);
}

function project(m: Member, c: Member) {
  const kx = 111.32 * Math.cos((c.lat * Math.PI) / 180);
  const dx = (m.lon - c.lon) * kx;
  const dy = (m.lat - c.lat) * 110.57;
  const d = Math.hypot(dx, dy) || 0.001;
  const r = rad(d);
  return { x: (dx / d) * r, y: (-dy / d) * r, km: d };
}

/** Request radar: concentric distance rings around the requester; holders as dots,
 * coloured by their reply. The rings for sent waves are drawn solid. */
export default function Radar({
  members,
  requesterId,
  broadcasts,
  wave,
}: {
  members: Member[];
  requesterId?: number;
  broadcasts: Bc[];
  wave: number;
}) {
  const center = members.find((m) => m.id === requesterId);
  const size = R * 2 + 64;
  const half = size / 2;
  if (!center) {
    return (
      <svg className="radar" viewBox={`0 0 ${size} ${size}`} role="img" aria-label="No active request">
        {RINGS.map((km) => (
          <circle key={km} cx={half} cy={half} r={rad(km)} className="ring" />
        ))}
        <text x={half} y={half + 4} textAnchor="middle" className="radar-empty">
          Send a request from the first phone
        </text>
      </svg>
    );
  }
  const byMember = new Map<number, Bc>();
  broadcasts.forEach((b) => byMember.set(b.member_id, b));
  return (
    <svg className="radar" viewBox={`0 0 ${size} ${size}`} role="img" aria-label="Who was asked, and how far away">
      <g transform={`translate(${half} ${half})`}>
        {RINGS.map((km) => (
          <g key={km}>
            <circle r={rad(km)} className="ring" />
            <text x={4} y={-rad(km) - 4} className="ring-label">
              {km} km
            </text>
          </g>
        ))}
        {wave > 0 && <circle key={`w${wave}`} r={rad(15)} className="wave-pulse" />}
        {members
          .filter((m) => m.id !== center.id && m.type !== "association")
          .map((m) => {
            const p = project(m, center);
            const b = byMember.get(m.id);
            const state = !b ? "idle" : b.reply === "no" ? "no" : b.reply ? "yes" : "asked";
            return (
              <g key={m.id} transform={`translate(${p.x} ${p.y})`} className={`dot ${state} t-${m.type}`}>
                {m.type === "dealer" ? <rect x={-6} y={-6} width={12} height={12} /> : m.type === "repair" ? (
                  <polygon points="0,-7 7,6 -7,6" />
                ) : (
                  <circle r={6} />
                )}
                {b && (
                  <text x={10} y={4} className="dot-label">
                    {code(m.name)}
                    <tspan className="dot-wave"> w{b.wave}</tspan>
                  </text>
                )}
              </g>
            );
          })}
        <g className="center">
          <circle r={9} />
          <text y={26} textAnchor="middle">
            {code(center.name)}
          </text>
        </g>
      </g>
    </svg>
  );
}
