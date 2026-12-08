import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Served behind the front door at /lore-ui/ (lore-coldstart's Caddyfile), like the demo at /lore-demo/.
// The panel's calls to api/... are proxied to the assistant's conversation service (make assistant-serve).
export default defineConfig({
  base: "/lore-ui/",
  plugins: [react()],
  server: {
    proxy: {
      "/lore-ui/api": {
        target: "http://127.0.0.1:8010",
        rewrite: (path) => path.replace(/^\/lore-ui\/api/, ""),
      },
    },
  },
});
