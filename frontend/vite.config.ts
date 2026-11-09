import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { buildInfo } from "./scripts/version.mjs";

// Investment OS v3 front-end prototype.
//
// `base: "./"` + hash routing are deliberate: the deliverable must open by
// double-clicking a single HTML file over the file:// protocol on macOS,
// with no local server and no Python. Absolute asset paths would break there.
export default defineConfig({
  define: { __BUILD_INFO__: JSON.stringify(buildInfo()) },
  base: "./",
  plugins: [react()],
  build: {
    outDir: "dist",
    assetsDir: "assets",
    sourcemap: false,
    target: "es2020",
    // Keep the bundle predictable for offline file:// use.
    chunkSizeWarningLimit: 1200,
  },
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
  },
  preview: {
    host: "127.0.0.1",
    port: 4173,
    strictPort: true,
  },
});
