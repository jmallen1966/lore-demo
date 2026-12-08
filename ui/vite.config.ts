import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Served behind the front door at /lore-ui/ (lore-coldstart's Caddyfile), like the demo at /lore-demo/.
// The panel's calls to api/... go to the assistant's conversation service (make assistant-serve) and
// ops/... to the HTTP API that runs operations for the canvas (make api-serve).
export default defineConfig({
  base: "/lore-ui/",
  plugins: [react()],
  server: {
    proxy: {
      "/lore-ui/api": {
        target: "http://127.0.0.1:8010",
        rewrite: (path) => path.replace(/^\/lore-ui\/api/, ""),
      },
      "/lore-ui/ops": {
        target: "http://127.0.0.1:8030",
        rewrite: (path) => path.replace(/^\/lore-ui\/ops/, ""),
      },
    },
  },
});
