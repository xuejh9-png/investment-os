/**
 * Capture the research pages against the *live* local bridge.
 *
 * This is the evidence script for the 2026-10-19 research-lab handoff: it screenshots
 * the real pages served from frontend/dist with `window.__INVESTMENT_OS_BRIDGE__`
 * injected, so what is captured is the same data the installed app renders — not the
 * file:// design fixture.
 *
 * Usage: node scripts/capture-research.mjs [port] [token]
 */

import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { chromium } from "playwright";

const BRIDGE_PORT = Number(process.argv[2] ?? 8791);
const TOKEN = process.argv[3] ?? "devtoken";
const BASE = process.env.PREVIEW_BASE ?? "http://127.0.0.1:8792";
// Resolve from the shell's cwd (frontend/): `new URL(...).pathname` percent-encodes the
// space in "Investment OS" and silently writes screenshots into a bogus directory.
const OUT = resolve(process.cwd(), "artifacts", "research-review") + "/";

const PAGES = [
  { hash: "#/market", name: "market" },
  { hash: "#/quant", name: "quant" },
  { hash: "#/opportunities", name: "opportunities" },
];

mkdirSync(OUT, { recursive: true });

const browser = await chromium.launch();
const context = await browser.newContext({ viewport: { width: 1280, height: 1500 }, deviceScaleFactor: 2 });
await context.addInitScript(
  ({ port, token }) => {
    window.__INVESTMENT_OS_BRIDGE__ = { port, token, db: "capture" };
  },
  { port: BRIDGE_PORT, token: TOKEN },
);

const errors = [];
for (const theme of ["light", "dark"]) {
  const page = await context.newPage();
  page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(`${theme} ${msg.text()}`);
  });
  page.on("pageerror", (err) => errors.push(`${theme} pageerror ${err.message}`));
  await page.addInitScript((value) => {
    window.localStorage.setItem("ios3.theme", value);
  }, theme);

  for (const item of PAGES) {
    await page.goto(`${BASE}/index.html${item.hash}`, { waitUntil: "domcontentloaded" });
    await page.waitForTimeout(3200);
    await page.screenshot({ path: `${OUT}${item.name}-${theme}.png`, fullPage: true });
    const title = await page.title();
    console.log(`captured ${item.name}-${theme}.png  title=${title}`);
  }
  await page.close();
}

await browser.close();

if (errors.length) {
  console.error("console errors:\n" + errors.join("\n"));
  process.exitCode = 1;
} else {
  console.log("no console errors");
}
