import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// In development, every call to /api/... is forwarded to the FastAPI backend
// (http://localhost:8000) with the /api prefix removed. The browser only
// talks to one address, so the backend needs no CORS settings.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: process.env.API_URL || "http://localhost:8000",
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
});