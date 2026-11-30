import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Where `uv run python -m copilot.console` listens (config/console.toml).
const API = "http://127.0.0.1:8765";
const DEV_PORT = 5173;
const DEV_ORIGINS = [`http://localhost:${DEV_PORT}`, `http://127.0.0.1:${DEV_PORT}`];

// The built page is committed, so running the console needs no Node.
export default defineConfig({
  plugins: [react()],
  base: "/",
  // `npm run dev`: the page reloads as files change, and /api goes to the running console.
  server: {
    host: "localhost",
    port: DEV_PORT,
    strictPort: true,
    proxy: {
      "/api": {
        target: API,
        changeOrigin: true,
        configure: (proxy) => {
          // The console accepts only its own origin. Only requests made by this dev page are
          // presented as that; any other origin is passed on unchanged and refused there.
          proxy.on("proxyReq", (outgoing, incoming) => {
            if (DEV_ORIGINS.includes(incoming.headers.origin)) outgoing.setHeader("origin", API);
          });
        },
      },
    },
  },
  build: {
    outDir: "../src/copilot/console/static",
    emptyOutDir: true,
    rollupOptions: {
      output: {
        entryFileNames: "assets/app.js",
        chunkFileNames: "assets/[name].js",
        assetFileNames: "assets/app.[ext]",
      },
    },
  },
});
