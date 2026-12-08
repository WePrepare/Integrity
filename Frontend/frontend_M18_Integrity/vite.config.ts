import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

/** M18 — Integrity, on its reserved port 5218 (PORTS.txt). Platform_Shell can mount `m18Routes` from `src/index.ts`. */
const API_TARGET = process.env.VITE_API_BASE ?? "http://127.0.0.1:8118";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  optimizeDeps: { exclude: ["@ai/core"] },
  server: {
    port: 5218,
    strictPort: true,
    proxy: {
      "/v1": { target: API_TARGET, changeOrigin: true },
      "/health": { target: API_TARGET, changeOrigin: true },
    },
  },
  preview: { port: 5218, strictPort: true },
});
