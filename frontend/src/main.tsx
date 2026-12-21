import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
// Self-hosted icon font: no third-party request, and it ships with each deploy.
// Outline set only; the app uses no filled icons.
import "@tabler/icons-webfont/dist/tabler-icons-outline.min.css";
import "./styles/tokens.css";
import "./styles/base.css";

const root = document.getElementById("root");
if (!root) throw new Error("Missing #root element");

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
