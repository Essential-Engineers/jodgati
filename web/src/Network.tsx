import { useEffect, useState } from "react";
import { Icon } from "./Icons";
import { get, simTime } from "./api";

const labels: Record<string, string> = {
  NEW_STOCK: "New stock available · Business contacted",
  IDENTIFIED: "Check the part before sending", BROADCASTING: "Search started",
  OFFERED: "Confirmed offer received", ACCEPTED: "Stock reserved", IN_TRANSIT: "Pickup verified",
  DELIVERED: "Delivery confirmed", CLOSED: "Request closed", UNFILLED: "Search ended without an offer",
  CANCELLED: "Request cancelled", EXPIRED: "Reservation expired", OFF_HOURS_ROUTING: "24-hour plants first",
};

type Area = { area: string; count: number; lat: number; lon: number; x: number; y: number };
type Areas = { home: string; areas: Area[]; map: { src: string; width: number; height: number; credit: string } };
const osmLink = (a: Area) => `https://www.openstreetmap.org/?mlat=${a.lat}&mlon=${a.lon}#map=14/${a.lat}/${a.lon}`;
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
        {failed ? <p className="notice">Map unavailable. Open an area below on OpenStreetMap.</p> :
          <figure className="area-map">
            <img src={data.map.src} width={data.map.width} height={data.map.height}
              alt={"Map of the industrial areas around " + data.home} onError={() => setFailed(true)} />
            {data.areas.filter(a => a.area === data.home || a.count).map(a =>
              <span key={a.area} className={"marker" + (a.area === data.home ? " home" : "")}
                style={{ left: a.x + "%", top: a.y + "%" }}>
                <i aria-hidden="true" /><b>{a.area}{a.count ? " · " + a.count : ""}</b>
              </span>)}
            <figcaption><a target="_blank" rel="noreferrer" href="https://www.openstreetmap.org/copyright">{data.map.credit}</a></figcaption>
          </figure>}
        {!failed && <small>Blue marks your area. Green marks other areas with approved suppliers.</small>}
        <ul className="area-list">{data.areas.map(a =>
          <li key={a.area} className={a.area === data.home ? "home" : ""}>
            <a target="_blank" rel="noreferrer" href={osmLink(a)}>{a.area}{a.area === data.home && " (you)"}</a>
            <b>{a.count}</b>
          </li>)}</ul>
        <small>Counts exclude your business. Markers show area centres. Pickup details are shared after reservation.</small>
      </>}
      {(failed || error) && <button className="text-link" onClick={() => {
        setError(""); setFailed(false); setRefresh(r => r + 1);
      }}>Retry map</button>}
    </section>
    <section className="panel trail">
      <h2>Request timeline</h2>
      {!activity.length ? <div className="empty"><b>Ready to search</b><p>Enter the marking on the failed part, box or machine nameplate.</p></div> :
        <ol>{activity.map((event: any, i: number) => <li key={i}>
          <time>{simTime(event.at)}</time>
          {event.type.startsWith("WAVE") ? "Wave " + event.type.slice(-1) + " · " + event.payload.asked + " suppliers contacted" :
            labels[event.type] || event.type}
        </li>)}</ol>}
    </section>
  </div>;
}
