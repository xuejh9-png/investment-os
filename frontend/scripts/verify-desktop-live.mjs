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
  await live.page.waitForSelector("text=盘中参考", { timeout: 30000 });
  await live.page.waitForTimeout(2500);

  const todayText = (await live.page.textContent("body")) ?? "";
  report.today = {
    hasIntradayStrip: /盘中参考/.test(todayText),
    hasFormalHint: /正式估值用日线/.test(todayText),
    hasDailyCoverageLabel: /日线报价覆盖/.test(todayText),
    hasIndexQuote: /上证指数/.test(todayText),
  };
  if (!report.today.hasIntradayStrip) problems.push("今日页没有盘中参考条");
  if (!report.today.hasFormalHint) problems.push("今日页没有说明正式估值用日线");
  if (!report.today.hasDailyCoverageLabel) problems.push("今日页仍把日线覆盖写成实时行情");
  if (!report.today.hasIndexQuote) problems.push("今日页盘中参考条没有渲染指数报价");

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

  // ------------------------------------------------------------- quotes page
  // Display-only intraday board: must render at least A-share + ETF + index, must say
  // out loud that these prices never enter the formal valuation, and must not overflow.
  const liveQuotes = await open("theme=light", "#/quotes", { port, token: TOKEN, db: DB });
  await liveQuotes.page.waitForSelector("text=最新可用报价", { timeout: 40000 });
  await liveQuotes.page.waitForTimeout(3000);
  const quoteRows = await liveQuotes.page.locator("tbody tr").count();
  const quoteText = (await liveQuotes.page.textContent("body")) ?? "";
  const quoteOverflow = await liveQuotes.page.evaluate(
    () => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1,
  );
  await liveQuotes.page.screenshot({ path: join(outDir, "07_quotes_light_live.png") });
  report.quotes = {
    rows: quoteRows,
    hasNotice: /不进入正式估值/.test(quoteText),
    hasProvider: /腾讯财经|新浪财经|东方财富/.test(quoteText),
    hasMarketState: /交易中|午间休市|已收盘|未开盘|集合竞价|休市/.test(quoteText),
    overflow: quoteOverflow,
  };
  if (quoteRows < 3) problems.push(`行情页只渲染了 ${quoteRows} 行（至少应有 3 个标的）`);
  if (!report.quotes.hasNotice) problems.push("行情页缺少「不进入正式估值」声明");
  if (!report.quotes.hasProvider) problems.push("行情页没有显示数据提供方");
  if (!report.quotes.hasMarketState) problems.push("行情页没有显示市场状态");
  if (quoteOverflow) problems.push("行情页出现横向溢出");
  if (liveQuotes.consoleErrors.length) problems.push(...liveQuotes.consoleErrors.map((e) => `quotes: ${e}`));
  await liveQuotes.context.close();

  // --------------------------------------------- quotes: provider failure keeps last board
  // Simulate "all three free sources failed" at the HTTP seam: the page must keep the last
  // good rows, show a plain-Chinese error, and never paint 0 or a demo price.
  const offlineQuotes = await open("theme=light", "#/quotes", { port, token: TOKEN, db: DB });
  await offlineQuotes.page.waitForSelector("text=最新可用报价", { timeout: 40000 });
  await offlineQuotes.page.waitForTimeout(2500);
  const rowsBeforeFailure = await offlineQuotes.page.locator("tbody tr").count();
  await offlineQuotes.page.route("**/api/quotes**", (route) => route.abort());
  await offlineQuotes.page.click('button[aria-label="立即刷新行情"]');
  await offlineQuotes.page.waitForTimeout(800);
  const offlineText = (await offlineQuotes.page.textContent("body")) ?? "";
  const rowsAfterFailure = await offlineQuotes.page.locator("tbody tr").count();
  report.quotes.offline = {
    rowsBeforeFailure,
    rowsAfterFailure,
    showsError: /行情接口不可用|无法连接本地数据服务/.test(offlineText),
    showsStaleLabel: /未更新/.test(offlineText),
  };
  if (rowsBeforeFailure < 3) problems.push("断网前行情页没有至少 3 行");
  if (rowsAfterFailure < rowsBeforeFailure) problems.push("行情请求失败后没有保留上一笔数据");
  if (!report.quotes.offline.showsError) problems.push("行情请求失败后没有显示明确错误");
  if (!report.quotes.offline.showsStaleLabel) problems.push("行情请求失败后行状态没有标成「未更新」");
  await offlineQuotes.page.screenshot({ path: join(outDir, "08_quotes_provider_failure.png") });
  await offlineQuotes.context.close();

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

  const quoteApi = await fetch(`http://127.0.0.1:${port}/api/quotes?symbols=600519,159567,sh000001`, {
    headers: { "x-investment-os-token": TOKEN },
  }).then((r) => r.json());
  report.api.quotes = {
    market_state: quoteApi.market_state,
    providers: quoteApi.providers,
    symbols: quoteApi.quotes.map((q) => q.symbol),
    stale_count: quoteApi.stale_count,
    errors: quoteApi.errors,
  };
  if (quoteApi.quotes.length < 3) problems.push("桥接 /api/quotes 返回少于 3 个标的");
  if (!quoteApi.notice) problems.push("桥接 /api/quotes 缺少「不进入正式估值」声明");

  // -------------------------------------------- no raw technical text on user pages
  // Three distinct failures are guarded here:
  //   1. provider errors (hostnames, URLs) must never reach an investment page;
  //   2. a live build must never label real ledger data as a "design demo";
  //   3. the UI must not contradict the API (e.g. claim account coverage that isn't there).
  const leaked = [];
  for (const [hash, label, readyText] of [
    ["#/today", "today", "本地账本已连接"],
    ["#/review", "review", "本地账本已连接"],
    ["#/holdings", "holdings", "本地账本已连接"],
    ["#/quotes", "quotes", "最新可用报价"],
  ]) {
    const pageCtx = await open("theme=light", hash, { port, token: TOKEN, db: DB });
    await pageCtx.page.waitForSelector(`text=${readyText}`, { timeout: 30000 });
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
