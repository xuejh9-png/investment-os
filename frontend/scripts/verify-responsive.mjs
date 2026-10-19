/**
 * Responsive + contrast evidence run.
 *
 * Uses the same frozen bridge and single-file UI as the real app, but opens Chromium at
 * the three sizes the owner actually uses: 1040×660 (minimum), 1200×800, 1440×900.
 * For each size and both themes it asserts:
 *   * no horizontal overflow;
 *   * the three index cards are never left as a 2+1 grid;
 *   * the quotes table keeps code / price / change visible;
 *   * key text meets WCAG AA 4.5:1 based on *computed* colours, not CSS tokens.
 *
 *   cd frontend && node scripts/verify-responsive.mjs
 */

import { chromium } from "@playwright/test";
import { spawn } from "node:child_process";
import { createInterface } from "node:readline";
import { existsSync, mkdirSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import net from "node:net";

const here = dirname(fileURLToPath(import.meta.url));
const frontend = resolve(here, "..");
const root = resolve(frontend, "..");
const distIndex = join(frontend, "dist", "index.html");
const outDir = resolve(root, "artifacts", "desktop-gate1", "responsive");
const DB = join(
  process.env.HOME ?? "",
  "Library/Application Support/com.investmentos.desktop-dev/data/investment_os.db",
);
const BIN = join(root, "desktop/src-tauri/binaries/investment-os-bridge-aarch64-apple-darwin");
const TOKEN = "responsive-check-token";

const SIZES = [
  { width: 1040, height: 660, label: "minimum" },
  { width: 1200, height: 800, label: "normal" },
  { width: 1440, height: 900, label: "wide" },
];
const THEMES = ["light", "dark"];
const PAGES = ["today", "quotes", "research", "opportunities", "review"];
const problems = [];
const report = { generatedAt: null, sizes: SIZES, runs: [] };

function freePort() {
  return new Promise((resolvePort) => {
    const server = net.createServer();
    server.listen(0, "127.0.0.1", () => {
      const { port } = server.address();
      server.close(() => resolvePort(port));
    });
  });
}

function startBridge() {
  return new Promise((resolveReady, reject) => {
    const child = spawn(BIN, ["--db", DB, "--port", "0", "--token", TOKEN, "--print-handshake"], {
      stdio: ["ignore", "pipe", "pipe"],
    });
    const rl = createInterface({ input: child.stdout });
    const timer = setTimeout(() => reject(new Error("bridge handshake timed out")), 30000);
    rl.on("line", (line) => {
      if (!line.startsWith("INVESTMENT_OS_BRIDGE ")) return;
      clearTimeout(timer);
      const payload = JSON.parse(line.slice("INVESTMENT_OS_BRIDGE ".length));
      resolveReady({ child, port: payload.port });
    });
    child.on("error", reject);
  });
}

async function contrastProbe(page) {
  return page.evaluate(() => {
    const parse = (value) => {
      const match = String(value).match(/rgba?\(([^)]+)\)/);
      if (!match) return null;
      const parts = match[1].split(",").map((item) => Number(item.trim()));
      return { r: parts[0], g: parts[1], b: parts[2], a: parts[3] ?? 1 };
    };
    const luminance = ({ r, g, b }) => {
      const channel = (value) => {
        const c = value / 255;
        return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
      };
      return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
    };
    const backgroundOf = (node) => {
      let current = node;
      while (current) {
        const colour = parse(getComputedStyle(current).backgroundColor);
        if (colour && colour.a > 0.01) return colour;
        current = current.parentElement;
      }
      return { r: 255, g: 255, b: 255, a: 1 };
    };
    const ratioOf = (selector) => {
      const element = document.querySelector(selector);
      if (!element) return null;
      const foreground = parse(getComputedStyle(element).color);
      if (!foreground) return null;
      const background = backgroundOf(element);
      const first = luminance(foreground);
      const second = luminance(background);
      return Number(((Math.max(first, second) + 0.05) / (Math.min(first, second) + 0.05)).toFixed(2));
    };
    return {
      h1: ratioOf("h1"),
      paragraph: ratioOf("main p"),
      tableHeader: ratioOf("th"),
      tableCell: ratioOf("td"),
      secondary: ratioOf(".text-text-secondary"),
    };
  });
}

async function rowGroups(page) {
  return page.evaluate(() => {
    const cards = Array.from(document.querySelectorAll('[data-testid="quote-strip-card"]')).map((element) => {
      const rect = element.getBoundingClientRect();
      return { x: Math.round(rect.x), y: Math.round(rect.y), width: Math.round(rect.width) };
    });
    const rows = new Map();
    for (const card of cards) {
      const key = card.y;
      rows.set(key, (rows.get(key) ?? 0) + 1);
    }
    return { count: cards.length, rowCounts: Array.from(rows.values()) };
  });
}

async function main() {
  for (const required of [distIndex, BIN, DB]) {
    if (!existsSync(required)) {
      console.error(`缺少必要文件：${required}`);
      process.exit(1);
    }
  }
  mkdirSync(outDir, { recursive: true });

  const { child, port } = await startBridge();
  const browser = await chromium.launch();

  for (const size of SIZES) {
    for (const theme of THEMES) {
      for (const pageName of PAGES) {
        const context = await browser.newContext({
          viewport: { width: size.width, height: size.height },
          deviceScaleFactor: 2,
          colorScheme: theme,
        });
        const page = await context.newPage();
        const consoleErrors = [];
        page.on("console", (msg) => {
          if (msg.type() === "error") consoleErrors.push(msg.text());
        });
        page.on("pageerror", (error) => consoleErrors.push(`pageerror: ${error.message}`));
        await page.addInitScript(
          (payload) => {
            window.__INVESTMENT_OS_DESKTOP__ = true;
            window.__INVESTMENT_OS_BRIDGE__ = payload;
          },
          { port, token: TOKEN, db: DB },
        );
        await page.goto(`file://${distIndex}?theme=${theme}&scenario=healthy#/${pageName}`, {
          waitUntil: "load",
        });
        await page.waitForSelector('nav[aria-label="工作空间页面"]', { timeout: 30000 });
        await page.waitForTimeout(pageName === "today" || pageName === "quotes" ? 2600 : 900);

        const overflow = await page.evaluate(
          () => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1,
        );
        const contrast = await contrastProbe(page);
        const run = {
          page: pageName,
          size: `${size.width}x${size.height}`,
          theme,
          overflow,
          contrast,
          consoleErrors: consoleErrors.length,
        };

        if (pageName === "today") {
          const groups = await rowGroups(page);
          run.indexCards = groups;
          if (groups.count === 3 && groups.rowCounts.includes(2)) {
            problems.push(`today ${size.width}x${size.height} ${theme}: 三指数卡出现 2+1（${groups.rowCounts.join("+")}）`);
          }
          if (groups.count !== 3) problems.push(`today ${size.width}x${size.height}: 指数卡数量 ${groups.count}，期望 3`);
        }

        if (pageName === "quotes") {
          const visible = await page.evaluate(() => {
            const cells = Array.from(document.querySelectorAll("tbody tr:first-child td")).slice(0, 3);
            const width = document.documentElement.clientWidth;
            return {
              cells: cells.length,
              rightEdges: cells.map((cell) => Math.round(cell.getBoundingClientRect().right)),
              viewport: width,
            };
          });
          run.quoteFirstThree = visible;
          if (visible.cells < 3 || visible.rightEdges.some((edge) => edge > visible.viewport + 1)) {
            problems.push(`quotes ${size.width}x${size.height} ${theme}: 代码/价格/涨跌幅未全部可见`);
          }
        }

        if (overflow) problems.push(`${pageName} ${size.width}x${size.height} ${theme}: 横向溢出`);
        for (const [key, value] of Object.entries(contrast)) {
          if (value !== null && value < 4.5) {
            problems.push(`${pageName} ${size.width}x${size.height} ${theme}: ${key} 对比度 ${value}:1 < 4.5`);
          }
        }
        if (consoleErrors.length) problems.push(`${pageName} ${size.width}x${size.height} ${theme}: console ${consoleErrors[0]}`);

        const file = join(outDir, `${pageName}_${size.width}x${size.height}_${theme}.png`);
        await page.screenshot({ path: file });
        run.screenshot = file;
        report.runs.push(run);
        await context.close();
      }
    }
  }

  await browser.close();
  child.kill();
  report.generatedAt = new Date().toISOString();
  report.problems = problems;
  writeFileSync(join(outDir, "report.json"), JSON.stringify(report, null, 2), "utf8");

  const summary = report.runs.map((run) => ({
    page: run.page,
    size: run.size,
    theme: run.theme,
    overflow: run.overflow,
    minContrast: Math.min(...Object.values(run.contrast).filter((value) => typeof value === "number")),
    indexRowCounts: run.indexCards?.rowCounts,
  }));
  console.log(JSON.stringify(summary, null, 1));
  if (problems.length) {
    console.error(`\n发现 ${problems.length} 个问题：`);
    problems.forEach((problem) => console.error(`  - ${problem}`));
    process.exitCode = 1;
  } else {
    console.log(`\n✅ ${report.runs.length} 个页面 × 尺寸/主题组合：无溢出、三卡非 2+1、关键文字对比度 ≥4.5:1。`);
  }
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
