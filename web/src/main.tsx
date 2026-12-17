import React from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";
import "./live.css";
import "./auth.css";
import App from "./App";

// Use the packaged fonts when available and system fonts in minimal offline builds.
import.meta.glob("../node_modules/@fontsource/ibm-plex-sans*/{400,500,600}.css", { eager: true });

createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
