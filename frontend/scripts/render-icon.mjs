/**
 * Render the vector icon master to a 1024×1024 transparent PNG.
 *
 * The SVG is the reusable source of truth; this script only rasterises it. It uses the
 * Playwright/Chromium already installed for the UI screenshot tests, so no ImageMagick
 * or other system dependency is introduced.
 *
 *   cd frontend && node scripts/render-icon.mjs
 */

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "../..");
const svgPath = resolve(root, "desktop/brand/app-icon.svg");
const outPath = resolve(root, "desktop/src-tauri/app-icon.png");

const svg = readFileSync(svgPath, "utf8");
const browser = await chromium.launch();
const page = await browser.newPage({
  viewport: { width: 1024, height: 1024 },
  deviceScaleFactor: 1,
});
await page.setContent(
  `<!doctype html><style>html,body{margin:0;padding:0;background:transparent;overflow:hidden}svg{display:block;width:1024px;height:1024px}</style>${svg}`,
  { waitUntil: "load" },
);
await page.screenshot({ path: outPath, omitBackground: true });
await browser.close();
console.log(`wrote ${outPath}`);
