import { lazy, StrictMode, Suspense } from "react";
import { createRoot } from "react-dom/client";

import "@fontsource/schibsted-grotesk/400.css";
import "@fontsource/schibsted-grotesk/500.css";
import "@fontsource/schibsted-grotesk/600.css";
import "@fontsource/schibsted-grotesk/700.css";
import "@fontsource/source-serif-4/400.css";
import "@fontsource/source-serif-4/400-italic.css";
import "@fontsource/source-serif-4/600.css";
import "@fontsource/source-serif-4/700.css";
import "@fontsource/ibm-plex-mono/400.css";
import "@fontsource/ibm-plex-mono/500.css";
import "@fontsource/ibm-plex-mono/600.css";

import "./index.css";
import { LandingPage } from "./components/LandingPage";

const Workspace = lazy(() => import("./App"));

const rootEl = document.getElementById("root");
if (!rootEl) {
  throw new Error("Root element #root not found");
}

createRoot(rootEl).render(
  <StrictMode>
    {window.location.pathname === "/" ? (
      <LandingPage />
    ) : (
      <Suspense fallback={<p role="status" className="p-4">Loading workspace…</p>}>
        <Workspace />
      </Suspense>
    )}
  </StrictMode>
);
