import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": "http://localhost:8000" } },
  // Production build is served by Django (WhiteNoise) from backend/frontend_dist.
  build: { outDir: "../backend/frontend_dist", emptyOutDir: true },
});
