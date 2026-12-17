import { useEffect, useState } from "react";
import { Icon } from "./Icons";
import { get, simTime } from "./api";

const labels: Record<string, string> = {
  IDENTIFIED: "Check the part before sending", BROADCASTING: "Search started",
  OFFERED: "Confirmed offer received", ACCEPTED: "Stock reserved", IN_TRANSIT: "Pickup verified",
  DELIVERED: "Delivery confirmed", CLOSED: "Request closed", UNFILLED: "Search ended without an offer",
  CANCELLED: "Request cancelled", EXPIRED: "Reservation expired", OFF_HOURS_ROUTING: "24-hour plants first",
};

type Areas = { home: string; areas: { area: string; count: number }[] };
export function mapsLink(place: string) {
  return "https://www.google.com/maps/search/?api=1&query=" + encodeURIComponent(place + ", Nagpur, Maharashtra, India");
}

export default function Network({ req }: { req: any }) {
  const [data, setData] = useState<Areas>();
  const [failed, setFailed] = useState(false);
  const [error, setError] = useState("");
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    let active = true;
    get<Areas>("/api/network").then(rows => { if (active) setData(rows); })
      .catch(e => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [refresh]);
  const activity = req?.timeline ?? [];
  const total = data?.areas.reduce((n, x) => n + x.count, 0);
  return <div className="network">
    <section className="panel map-panel">
      <div className="between"><h2>Supplier network</h2><span><Icon name="pin" />Nagpur</span></div>
      {error && <p role="alert">{error}</p>}
      {data && <>
        <small>{total ? total + " approved suppliers across nearby industrial areas." :
          "No other suppliers have been approved yet. You can still add inventory and prepare a request."}</small>
        {failed ? <p className="notice">Map unavailable. Open an area below in Google Maps.</p> :
          <img className="map-image" src="/api/network/map" width="640" height="360" alt={"Industrial areas around " + data.home}
            onError={() => setFailed(true)} />}
        {!failed && <small>Blue marks your area. Green marks other areas with approved suppliers.</small>}
        <ul className="area-list">{data.areas.map(({ area, count }) =>
          <li key={area} className={area === data.home ? "home" : ""}>
            <a target="_blank" rel="noreferrer" href={mapsLink(area)}>{area}{area === data.home && " (you)"}</a>
            <b>{count}</b>
          </li>)}</ul>
        <small>Counts exclude your business. Markers show area centres. Pickup details are shared after reservation.</small>
      </>}
      {(failed || error) && <button className="text-link" onClick={() => {
        setError(""); setFailed(false); setRefresh(r => r + 1);
      }}>Retry map</button>}
    </section>
    <section className="panel trail">
      <h2>Request timeline</h2>
      {!activity.length ? <div className="empty"><b>Ready to search</b><p>Enter the full marking on the bearing or box.</p></div> :
        <ol>{activity.map((event: any, i: number) => <li key={i}>
          <time>{simTime(event.at)}</time>
          {event.type.startsWith("WAVE") ? "Wave " + event.type.slice(-1) + " · " + event.payload.asked + " suppliers contacted" :
            labels[event.type] || event.type}
        </li>)}</ol>}
    </section>
  </div>;
}
