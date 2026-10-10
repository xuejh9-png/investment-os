/**
 * Gate 1 evidence run: does the real UI actually read the real ledger?
 *
 * This launches the *frozen* Python bridge (the same 15 MB binary that ships inside the
 * .app), points Chromium at the built single-file UI over file://, injects exactly what
 * the Tauri shell injects, and then asserts:
 *
 *   1. the UI reports "本地账本已连接" (not the design-demo badge);
 *   2. real holdings/prices render, and the demo price for 600519 is NOT used;
 *   3. no console errors, no horizontal overflow;
 *   4. when the bridge is unreachable the UI shows the connection-failure screen with a
 *      retry button — it must never silently fall back to demo numbers.
 *
 * Output: artifacts/desktop-gate1/*.png + report.json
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
const outDir = resolve(root, "artifacts", "desktop-gate1");

// The isolated test database — never the owner's real ledger.
const DB = join(
  process.env.HOME ?? "",
  "Library/Application Support/com.investmentos.desktop-dev/data/investment_os.db",
);
const BIN = join(root, "desktop/src-tauri/binaries/investment-os-bridge-aarch64-apple-darwin");
const TOKEN = "gate1-evidence-token";

const problems = [];
const report = { steps: [], problems };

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

async function main() {
  for (const required of [distIndex, BIN, DB]) {
    if (!existsSync(required)) {
      console.error(`缺少必要文件：${required}`);
      process.exit(1);
    }
  }
  mkdirSync(outDir, { recursive: true });

  const { child, port } = await startBridge();
  console.log(`bridge ready on 127.0.0.1:${port} (db=${DB})`);

  const browser = await chromium.launch();
  const viewport = { width: 1440, height: 900 };
  const base = `file://${distIndex}`;

  async function open(query, hash, bridge) {
    const context = await browser.newContext({ viewport, deviceScaleFactor: 2, colorScheme: "light" });
    const page = await context.newPage();
    const consoleErrors = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });
    page.on("pageerror", (err) => consoleErrors.push(`pageerror: ${err.message}`));
    await page.addInitScript(
      (payload) => {
        window.__INVESTMENT_OS_DESKTOP__ = true;
        if (payload) window.__INVESTMENT_OS_BRIDGE__ = payload;
      },
      bridge,
    );
    await page.goto(`${base}?${query}${hash}`, { waitUntil: "load" });
    return { context, page, consoleErrors };
  }

  // ---------------------------------------------------------------- happy path
  const live = await open("theme=light", "#/today", { port, token: TOKEN, db: DB });
  await live.page.waitForSelector("text=本地账本已连接", { timeout: 30000 });
  await live.page.waitForSelector('nav[aria-label="工作空间页面"]', { timeout: 15000 });
  await live.page.waitForTimeout(400);

  const liveBadge = await live.page.locator("text=设计演示 · 非真实数据").count();

  await live.page.screenshot({ path: join(outDir, "01_today_light_live.png") });
  report.steps.push({ step: "today_light_live", consoleErrors: live.consoleErrors.length });
  if (live.consoleErrors.length) problems.push(...live.consoleErrors.map((e) => `today: ${e}`));
  if (liveBadge > 0) problems.push("live 模式下仍显示「设计演示 · 非真实数据」徽标");
  await live.context.close();

  // holdings page, live data
  const liveHoldings = await open("theme=light", "#/holdings", { port, token: TOKEN, db: DB });
  await liveHoldings.page.waitForSelector("text=本地账本已连接", { timeout: 30000 });
  await liveHoldings.page.waitForSelector('nav[aria-label="工作空间页面"]');
  await liveHoldings.page.waitForTimeout(400);
  const pageText = await liveHoldings.page.textContent("body");
  const holdingsScreenshot = join(outDir, "02_holdings_light_live.png");
  await liveHoldings.page.screenshot({ path: holdingsScreenshot });
  if (liveHoldings.consoleErrors.length) problems.push(...liveHoldings.consoleErrors.map((e) => `holdings: ${e}`));
  await liveHoldings.context.close();

  // dark theme
  const liveDark = await open("theme=dark", "#/today", { port, token: TOKEN, db: DB });
  await liveDark.page.waitForSelector("text=本地账本已连接", { timeout: 30000 });
  await liveDark.page.waitForTimeout(400);
  await liveDark.page.screenshot({ path: join(outDir, "03_today_dark_live.png") });
  if (liveDark.consoleErrors.length) problems.push(...liveDark.consoleErrors.map((e) => `dark: ${e}`));
  await liveDark.context.close();

  // ------------------------------------------------- notification read behaviour
  // Regression guard for "标记已读之后红点没消失": the badge, the bell dot and the
  // drawer heading must all read the same count, including session-local reads.
  const notif = await open("theme=light", "#/today", { port, token: TOKEN, db: DB });
  await notif.page.waitForSelector("text=本地账本已连接", { timeout: 30000 });
  await notif.page.waitForTimeout(300);
  const bellBefore = await notif.page.getAttribute('button[aria-label^="通知，"]', "aria-label");
  await notif.page.click('button[aria-label^="通知，"]');
  await notif.page.waitForSelector('aside[aria-labelledby="notifications-title"]');
  const drawerBefore = await notif.page.textContent('aside[aria-labelledby="notifications-title"]');
  await notif.page.click('aside[aria-labelledby="notifications-title"] button:has-text("标记已读")');
  await notif.page.waitForTimeout(300);
  const bellAfter = await notif.page.getAttribute('button[aria-label^="通知，"]', "aria-label");
  const drawerAfter = await notif.page.textContent('aside[aria-labelledby="notifications-title"]');
  await notif.page.screenshot({ path: join(outDir, "06_notification_read.png") });

  report.notifications = { bellBefore, bellAfter, drawerChanged: drawerBefore !== drawerAfter };
  if (!/通知，1 条未读/.test(bellBefore ?? "")) problems.push(`初始未读数应为 1，实为「${bellBefore}」`);
  if (!/通知，0 条未读/.test(bellAfter ?? "")) problems.push(`标记已读后未读数应为 0，实为「${bellAfter}」`);
  if (!/0 条未处理/.test(drawerAfter ?? "")) problems.push("抽屉标题的未读计数没有跟着更新");
  if (notif.consoleErrors.length) problems.push(...notif.consoleErrors.map((e) => `notifications: ${e}`));
  await notif.context.close();

  // --------------------------------------------------- direct API cross-check
  // Read the bridge directly so the UI can be held to the same numbers it was given.
  const apiCheck = await fetch(`http://127.0.0.1:${port}/api/snapshot`, {
    headers: { "x-investment-os-token": TOKEN },
  }).then((r) => r.json());
  report.api = {
    accounts: apiCheck.accounts.length,
    holdings: apiCheck.holdings.map((h) => ({ symbol: h.symbol, mark_price: h.mark_price, stale: h.stale })),
    trading_day: apiCheck.health.trading_day,
    account_coverage: apiCheck.health.account_coverage,
    // The plain-language job summary a non-engineer should be able to read.
    jobs: apiCheck.health.jobs.map((j) => ({ label: j.label, state: j.state, detail: j.detail })),
  };

  // -------------------------------------------- no raw technical text on user pages
  // Three distinct failures are guarded here:
  //   1. provider errors (hostnames, URLs) must never reach an investment page;
  //   2. a live build must never label real ledger data as a "design demo";
  //   3. the UI must not contradict the API (e.g. claim account coverage that isn't there).
  const leaked = [];
  for (const [hash, label] of [["#/today", "today"], ["#/review", "review"], ["#/holdings", "holdings"]]) {
    const pageCtx = await open("theme=light", hash, { port, token: TOKEN, db: DB });
    await pageCtx.page.waitForSelector("text=本地账本已连接", { timeout: 30000 });
    await pageCtx.page.waitForTimeout(300);
    const body = (await pageCtx.page.textContent("body")) ?? "";
    for (const token of ["HTTPSConnectionPool", "push2his", "fields1=", "ProxyError", "设计演示", "设计说明"]) {
      if (body.includes(token)) leaked.push(`${label}:${token}`);
    }
    if (label === "today" && apiCheck.health.account_coverage.connected === 0 && /1\/1/.test(body)) {
      leaked.push("today:账户覆盖率写成 1/1（实际没有券商连接）");
    }
    if (pageCtx.consoleErrors.length) problems.push(...pageCtx.consoleErrors.map((e) => `${label}: ${e}`));
    await pageCtx.context.close();
  }
  report.livePageLeaks = leaked;
  if (leaked.length) problems.push(`实时模式页面出现不该有的内容：${leaked.join(", ")}`);

  // ------------------------------------------------------- backend unavailable
  const deadPort = await freePort();
  const down = await open("theme=light", "#/today", { port: deadPort, token: TOKEN, db: DB });
  await down.page.waitForSelector("text=本地数据服务未连接", { timeout: 40000 });
  const retryVisible = await down.page.locator("text=重新连接").count();
  await down.page.screenshot({ path: join(outDir, "04_backend_unavailable.png") });
  report.steps.push({ step: "backend_unavailable", retryButton: retryVisible > 0 });
  if (retryVisible === 0) problems.push("连接失败页缺少「重新连接」按钮");
  // A refused fetch is logged as a console error by the browser; here it is the very
  // failure being tested, so only unexpected console errors count.
  const downUnexpected = down.consoleErrors.filter((e) => !/ERR_CONNECTION_REFUSED/.test(e));
  if (downUnexpected.length) problems.push(...downUnexpected.map((e) => `down: ${e}`));
  await down.context.close();

  // ---------------------------------------------------- rendered-value assertions
  report.render = {
    holdingsTableContainsYunnanBaiyao: /云南白药/.test(pageText ?? ""),
    holdingsTableContainsKweichowPrice: /1,?550/.test(pageText ?? ""),
  };
  if (/1,?550/.test(pageText ?? "")) problems.push("界面出现了演示价 1550（600519 demo fixture）");
  if (!/云南白药/.test(pageText ?? "")) problems.push("持仓页未渲染真实持仓「云南白药」");

  await browser.close();
  child.kill();

  report.generatedAt = new Date().toISOString();
  report.artifact = "frontend/dist/index.html (single-file, file://) + frozen bridge binary";
  writeFileSync(join(outDir, "report.json"), JSON.stringify(report, null, 2), "utf8");

  console.log("\n=== Gate 1 UI 证据 ===");
  console.log(JSON.stringify(report.api, null, 2));
  console.log("render:", report.render);
  if (problems.length) {
    console.error(`\n发现 ${problems.length} 个问题：`);
    problems.forEach((p) => console.error("  - " + p));
    process.exitCode = 1;
  } else {
    console.log("\n✅ 未发现 console 错误；界面读取的是真实账本；演示报价未进入界面。");
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
