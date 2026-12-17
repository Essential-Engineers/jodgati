import React from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";
import "./live.css";
import "./auth.css";
import App from "./App";
import DemoApp from "./DemoApp";

// Use the packaged fonts when available and system fonts in minimal offline builds.
import.meta.glob("../node_modules/@fontsource/ibm-plex-sans*/{400,500,600}.css", { eager: true });

// The server reports demo mode (JODGATI_DEMO=1, localhost only); otherwise the accounts app.
fetch("/api/health").then(r => r.json()).catch(() => ({})).then((h: { demo?: boolean }) =>
  createRoot(document.getElementById("root")!).render(
    <React.StrictMode>
      {h.demo ? <DemoApp /> : <App />}
    </React.StrictMode>,
  ));
