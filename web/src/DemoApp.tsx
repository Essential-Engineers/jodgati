import { useEffect, useState } from "react";
import Demo from "./Demo";
import Dashboard from "./Dashboard";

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
      <header className="topbar">
        <a className="brand" href="#demo">
          <span className="brand-mark" aria-hidden="true" />
          Jodgati
        </a>
        <nav>
          {PAGES.map((p) => (
            <a key={p.id} href={`#${p.id}`} className={page === p.id ? "active" : ""}>
              {p.label}
            </a>
          ))}
        </nav>
        <span className="demo-badge">Demo data, no real companies</span>
      </header>
      <main>
        {page === "demo" && <Demo />}
        {page === "dashboard" && <div className="wrap"><Dashboard /></div>}
      </main>
    </div>
  );
}
