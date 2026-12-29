import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
import agentPlugin from "./agent-plugin.js";

const here = fileURLToPath(new URL(".", import.meta.url));

export default defineConfig({
  plugins: [agentPlugin()],
  server: {
    // This Mac only: nothing on the network can reach it.
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    // Owlbear's page fetches manifest.json and the icon from here.
    cors: { origin: ["https://www.owlbear.rodeo", "https://owlbear.rodeo"] },
  },
  build: {
    rollupOptions: {
      input: {
        popover: resolve(here, "index.html"),
        background: resolve(here, "background.html"),
        sheet: resolve(here, "sheet.html"),
        sheetBackground: resolve(here, "sheet-background.html"),
      },
    },
  },
});
