import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// The dev server forwards API calls, so the app and API share one origin as in
// production: the browser keeps the workspace cookie, and there's no CORS.
const API = "http://127.0.0.1:8000";
const proxy = { "/api": API, "/oauth": API, "/health": API };

export default defineConfig({
  plugins: [react()],
  server: { port: 3000, strictPort: true, proxy },
  preview: { port: 3000, strictPort: true },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    css: false,
  },
});
