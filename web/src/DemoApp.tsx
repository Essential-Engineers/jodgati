import { useEffect, useState } from "react";
import Demo from "./Demo";
import Dashboard from "./Dashboard";
import { Bearing } from "./Icons";

// Local three-phone demo shell (server started with JODGATI_DEMO=1). No logins.
const PAGES = [
  { id: "demo", label: "Live request" },
  { id: "dashboard", label: "Cluster dashboard" },
];

function currentPage() {
  const h = window.location.hash.replace("#", "");
  return PAGES.some((p) => p.id === h) ? h : "demo";
}

export default function DemoApp() {
  const [page, setPage] = useState(currentPage());
  useEffect(() => {
    const on = () => setPage(currentPage());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return (
    <div className="shell">
      {/* same header as the accounts app, so both read as one product */}
      <header className="mast"><div className="wrap mast-inner">
        <a className="wordmark" href="#demo"><Bearing />Jodgati</a>
        <nav>
          {PAGES.map((p) => (
            <a key={p.id} href={`#${p.id}`} aria-current={page === p.id ? "page" : undefined}>
              {p.label}
            </a>
          ))}
        </nav>
        <div className="tools"><span className="demo-badge">Demo data, no real companies</span></div>
      </div></header>
      <main>
        {page === "demo" && <Demo />}
        {page === "dashboard" && <div className="wrap"><Dashboard /></div>}
      </main>
    </div>
  );
}
