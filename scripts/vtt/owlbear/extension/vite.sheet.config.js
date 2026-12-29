// Builds the public copy of the character sheet for GitHub Pages: the sheet
// and nothing else. The pilot loader and its agent bridge stay on this Mac.
//
//   npm run build:sheet    writes dist-sheet/

import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";

const here = fileURLToPath(new URL(".", import.meta.url));
const read = (path) => readFileSync(resolve(here, path), "utf8");
// Pages serves the repo at https://wburke1990.github.io/dnd/.
const BASE = "/dnd/";

/** Owlbear reads manifest paths from the site's root, so they need the folder. */
export function publicManifest(text, base = BASE) {
  const manifest = JSON.parse(text);
  const at = (path) => base + path.replace(/^\//, "");
  manifest.background_url = at(manifest.background_url);
  manifest.action.icon = at(manifest.action.icon);
  manifest.action.popover = at(manifest.action.popover);
  return `${JSON.stringify(manifest, null, 2)}\n`;
}

const sheetFiles = {
  name: "nila-sheet-files",
  generateBundle() {
    const add = (fileName, source) => this.emitFile({ type: "asset", fileName, source });
    add("sheet-manifest.json", publicManifest(read("public/sheet-manifest.json")));
    add("sheet-icon.svg", read("public/sheet-icon.svg"));
  },
};

export default defineConfig({
  base: BASE,
  publicDir: false,
  plugins: [sheetFiles],
  build: {
    outDir: "dist-sheet",
    rollupOptions: {
      input: { sheet: resolve(here, "sheet.html"), background: resolve(here, "sheet-background.html") },
    },
  },
});
