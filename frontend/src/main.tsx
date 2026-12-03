import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { HashRouter } from "react-router-dom";
import { App } from "./app/App";
import { HealthProvider } from "./app/HealthContext";
import "./styles/index.css";

const container = document.getElementById("root");
if (!container) throw new Error("Root element not found");

createRoot(container).render(
  <StrictMode>
    <HashRouter>
      <HealthProvider>
        <App />
      </HealthProvider>
    </HashRouter>
  </StrictMode>,
);
