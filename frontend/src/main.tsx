import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { HashRouter } from "react-router-dom";
import { App } from "./app/App";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { HealthProvider } from "./app/HealthContext";
import { BrowserLogin } from "./components/BrowserLogin";
import "./styles/index.css";

const container = document.getElementById("root");
if (!container) throw new Error("Root element not found");

createRoot(container).render(
  <StrictMode>
    <ErrorBoundary>
      <BrowserLogin>
      <HashRouter>
        <HealthProvider>
          <App />
        </HealthProvider>
      </HashRouter>
      </BrowserLogin>
    </ErrorBoundary>
  </StrictMode>,
);
