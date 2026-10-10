/**
 * Post-build step: inline the emitted JS/CSS into a single index.html.
 *
 * Why this exists: macOS users open this deliverable by double-clicking an HTML file
 * (file:// protocol). Browsers refuse to fetch *external* ES modules over file://
 * (origin "null" fails the CORS check), so a normal Vite build shows a blank page.
 * An INLINE module script needs no fetch and therefore runs fine from file://.
 *
 * Result: dist/index.html is self-contained — no server, no assets folder, no Python.
 */

import { readFileSync, writeFileSync, readdirSync, rmSync, existsSync } from "node:fs";
import { join, dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const dist = resolve(here, "..", "dist");
const indexPath = join(dist, "index.html");

if (!existsSync(indexPath)) {
  console.error("[inline] dist/index.html not found — run vite build first.");
  process.exit(1);
}

let html = readFileSync(indexPath, "utf8");
const used = [];

// <script type="module" crossorigin src="./assets/x.js"></script>  ->  inline
html = html.replace(
  /<script\b[^>]*\bsrc="([^"]+)"[^>]*><\/script>/g,
  (match, src) => {
    const file = join(dist, src.replace(/^\.?\//, ""));
    if (!existsSync(file)) return match;
    used.push(file);
    const code = readFileSync(file, "utf8");
    // Keep type="module": inline modules execute from file:// whereas external ones cannot.
    return `<script type="module">\n${code}\n</script>`;
  },
);

// <link rel="stylesheet" href="./assets/x.css">  ->  inline
html = html.replace(
  /<link\b[^>]*\brel="stylesheet"[^>]*\bhref="([^"]+)"[^>]*>/g,
  (match, href) => {
    const file = join(dist, href.replace(/^\.?\//, ""));
    if (!existsSync(file)) return match;
    used.push(file);
    const css = readFileSync(file, "utf8");
    return `<style>\n${css}\n</style>`;
  },
);

// Drop modulepreload hints: everything is inline now.
html = html.replace(/<link\b[^>]*\brel="modulepreload"[^>]*>\s*/g, "");

const banner = `<!--
  Investment OS v3 · 高保真前端原型（PR-1 / PR-2）
  单文件构建产物：JS 与 CSS 已内联，可在 macOS 上直接双击通过 file:// 打开。
  界面内所有数值均为设计演示数据，未连接任何真实券商或数据库。
  由 frontend/ 构建生成 —— 请勿手工编辑本文件；改动请改 frontend/src 后重新构建。
-->
`;
if (!html.includes("单文件构建产物")) html = html.replace(/<!doctype html>/i, `<!doctype html>\n${banner}`);

writeFileSync(indexPath, html, "utf8");

// Remove now-unused emitted assets so dist contains exactly one artifact.
const assetsDir = join(dist, "assets");
if (existsSync(assetsDir)) rmSync(assetsDir, { recursive: true, force: true });

const remaining = readdirSync(dist);
console.log(`[inline] inlined ${used.length} asset(s); dist now contains: ${remaining.join(", ")}`);
console.log(`[inline] dist/index.html size: ${(readFileSync(indexPath).length / 1024).toFixed(1)} kB`);
