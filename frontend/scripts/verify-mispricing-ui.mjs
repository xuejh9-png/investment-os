/**
 * 单公司错价研究工作台的实机验收（真实 .app 内的同一份冻结桥接 + 构建后的单文件 UI）。
 *
 * 覆盖：
 *   1. 600519 从研究页进入 → 财务事实面板显示报告期/公告日/来源/覆盖率；
 *   2. 合并净利润与推算归母分开显示，缺失字段标「未知」；
 *   3. 「用参考价 / 用推算 EPS」是显式点击，填入后三情景可算出区间；
 *   4. 刷新后草稿保留；清空后回到「证据不足」；
 *   5. 未覆盖代码不给任何自动填入；ETF 不显示工业 PE 模型；
 *   6. 浅色 / 深色 / 小窗口均无横向溢出、无 console 错误。
 *
 * 输出：artifacts/desktop-gate1/mispricing/*.png + report.json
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
const outDir = resolve(root, "artifacts", "desktop-gate1", "mispricing");
const BIN = join(root, "desktop/src-tauri/binaries/investment-os-bridge-aarch64-apple-darwin");

// 隔离账本：只用于持仓/报价；财务事实来自本机真实研究库（只读）。
const DEV_DB = join(
  process.env.HOME ?? "",
  "Library/Application Support/com.investmentos.desktop-dev/data/investment_os.db",
);
const REAL_HOME = join(
  process.env.HOME ?? "",
  "Library/Application Support/com.investmentos.desktop",
);
const TOKEN = "mispricing-evidence-token";

const problems = [];
const report = { generatedAt: new Date().toISOString(), steps: [], problems };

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
    const child = spawn(
      BIN,
      ["--db", DEV_DB, "--port", "0", "--token", TOKEN, "--print-handshake"],
      { stdio: ["ignore", "pipe", "pipe"], env: { ...process.env, INVESTMENT_OS_DATA_DIR: REAL_HOME } },
    );
    const rl = createInterface({ input: child.stdout });
    const timer = setTimeout(() => reject(new Error("bridge handshake timed out")), 30000);
    rl.on("line", (line) => {
      if (!line.startsWith("INVESTMENT_OS_BRIDGE ")) return;
      clearTimeout(timer);
      resolveReady({ child, port: JSON.parse(line.slice("INVESTMENT_OS_BRIDGE ".length)).port });
    });
    child.on("error", reject);
  });
}

async function openPage(browser, { query = "theme=light", hash, viewport = { width: 1440, height: 1000 }, port }) {
  const context = await browser.newContext({ viewport, deviceScaleFactor: 2 });
  const page = await context.newPage();
  const consoleErrors = [];
  const failedRequests = [];
  page.on("requestfailed", (req) => {
    failedRequests.push(`${req.url()} :: ${req.failure()?.errorText ?? ""}`);
  });
  page.on("console", (msg) => {
    if (msg.type() === "error") consoleErrors.push(msg.text());
  });
  page.on("pageerror", (err) => consoleErrors.push(`pageerror: ${err.message}`));
  await page.addInitScript(
    (payload) => {
      window.__INVESTMENT_OS_DESKTOP__ = true;
      window.__INVESTMENT_OS_BRIDGE__ = payload;
    },
    { port, token: TOKEN, db: DEV_DB },
  );
  await page.goto(`file://${distIndex}?${query}#${hash}`, { waitUntil: "load" });
  return { context, page, consoleErrors, failedRequests };
}

function overflow(page) {
  return page.evaluate(
    () => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1,
  );
}

/** 页面在内部滚动容器里，截图前先回到顶部，避免只截到半块面板。 */
async function toTop(page) {
  await page.evaluate(() => {
    document.querySelector("main")?.scrollTo(0, 0);
    window.scrollTo(0, 0);
  });
  await page.waitForTimeout(250);
}

async function main() {
  for (const required of [distIndex, BIN]) {
    if (!existsSync(required)) {
      console.error(`缺少必要文件：${required}`);
      process.exit(1);
    }
  }
  if (!existsSync(join(REAL_HOME, "research", "pit.db"))) {
    console.error(`缺少真实研究库：${join(REAL_HOME, "research", "pit.db")}`);
    process.exit(1);
  }
  mkdirSync(outDir, { recursive: true });

  const { child, port } = await startBridge();
  report.bridgePort = port;
  console.log(`bridge ready on 127.0.0.1:${port}`);
  // 握手行先到、端口刚绑定，UI 的第一次 /health 允许重试；给 500ms 消掉启动竞态。
  await new Promise((resolveWait) => setTimeout(resolveWait, 500));
  const browser = await chromium.launch();

  try {
    // ------------------------------------------------------------ 1. 已覆盖公司
    const live = await openPage(browser, { hash: "/research/600519", port });
    await live.page.waitForSelector("text=财务事实", { timeout: 40000 });
    await live.page.waitForSelector("text=本地库已覆盖", { timeout: 20000 });
    await live.page.waitForTimeout(1200);

    const text = (await live.page.textContent("body")) ?? "";
    const coverage = {
      hasName: /贵州茅台/.test(text),
      hasPeriod: /2025-12-31/.test(text),
      hasAnnounced: /2026-04-17/.test(text),
      hasSource: /baostock/.test(text),
      hasDerivedParent: /823\.20 亿元/.test(text),
      hasConsolidated: /853\.10 亿元/.test(text),
      warnsNotParent: /不能当归母/.test(text),
      warnsRestatement: /更正/.test(text),
      hasUnknownSection: /缺失与不可用字段/.test(text),
      hasDraftHeading: /三情景估值草稿/.test(text),
    };
    report.coverage = coverage;
    for (const [key, value] of Object.entries(coverage)) {
      if (!value) problems.push(`600519 面板缺少：${key}`);
    }
    if (await overflow(live.page)) problems.push("600519 浅色页面横向溢出");
    await toTop(live.page);
    await live.page.screenshot({ path: join(outDir, "01_600519_light.png"), fullPage: true });
    await live.page.locator("section.card").filter({ hasText: "财务事实" }).first()
      .screenshot({ path: join(outDir, "01b_600519_facts.png") });

    // ------------------------------------------------------------ 2. 采用事实并计算
    await live.page.getByRole("button", { name: /用参考价/ }).click();
    await live.page.getByRole("button", { name: /用推算 EPS/ }).click();
    const epsValue = await live.page
      .getByLabel("基准：可持续 EPS（元/股）")
      .inputValue();
    if (Math.abs(Number(epsValue) - 65.736665) > 1e-6) {
      problems.push(`采用推算 EPS 后输入值异常：${epsValue}`);
    }
    const priceValue = await live.page.getByLabel("当前参考价（元/股）").inputValue();
    if (!(Number(priceValue) > 0)) problems.push("采用参考价后价格输入为空");

    const eps = Number(epsValue);
    await live.page.getByLabel("悲观：可持续 EPS（元/股）").fill((eps * 0.8).toFixed(4));
    await live.page.getByLabel("悲观：合理 PE 倍数").fill("18");
    await live.page.getByLabel("基准：合理 PE 倍数").fill("22");
    await live.page.getByLabel("乐观：可持续 EPS（元/股）").fill((eps * 1.2).toFixed(4));
    await live.page.getByLabel("乐观：合理 PE 倍数").fill("26");
    await live.page.getByLabel("资料 / 估值基准日期").fill("2026-11-05");
    const sourceValue = await live.page.getByLabel("数据来源与口径（必填）").inputValue();
    if (!/推算/.test(sourceValue)) problems.push("采用 EPS 后「数据来源」没有写明推算口径");
    await live.page
      .getByLabel("反方解释 / 最可能导致估值错误的风险（必填）")
      .fill("白酒需求下滑、渠道库存高企、增速回落导致估值中枢下移");

    await live.page.waitForSelector("text=当前价格相对", { timeout: 10000 });
    const resultText = (await live.page.textContent("body")) ?? "";
    const scenarios = {
      hasBear: /悲观情景/.test(resultText),
      hasBase: /基准情景/.test(resultText),
      hasBull: /乐观情景/.test(resultText),
      hasDiscount: /折价/.test(resultText),
      noEvidenceWarning: !/证据或假设不足/.test(resultText),
    };
    report.scenarios = scenarios;
    for (const [key, value] of Object.entries(scenarios)) {
      if (!value) problems.push(`三情景计算结果缺少：${key}`);
    }
    await toTop(live.page);
    await live.page.screenshot({ path: join(outDir, "02_600519_calculated_light.png"), fullPage: true });
    const workbench = live.page.locator("section.card").filter({ hasText: "错价研究 · 三情景估值草稿" }).first();
    await workbench.screenshot({ path: join(outDir, "02b_600519_scenarios.png") });

    // ------------------------------------------------------------ 3. 刷新后草稿保留
    await live.page.reload({ waitUntil: "load" });
    await live.page.waitForSelector("text=财务事实", { timeout: 40000 });
    await live.page.waitForTimeout(1000);
    const afterReload = await live.page
      .getByLabel("基准：可持续 EPS（元/股）")
      .inputValue();
    report.draftPersisted = Math.abs(Number(afterReload) - eps) < 1e-9;
    if (!report.draftPersisted) problems.push("刷新后草稿未保留");

    // ------------------------------------------------------------ 4. 清空回到未计算态
    await live.page.getByRole("button", { name: /清空此标的草稿/ }).click();
    await live.page.waitForTimeout(300);
    const cleared = (await live.page.textContent("body")) ?? "";
    const emptyEps = await live.page.getByLabel("基准：可持续 EPS（元/股）").inputValue();
    report.clear = { epsEmpty: emptyEps === "", showsInsufficient: /证据或假设不足/.test(cleared) };
    if (!report.clear.epsEmpty) problems.push("清空后 EPS 输入仍有值");
    if (!report.clear.showsInsufficient) problems.push("清空后没有回到「证据不足」态");

    // ------------------------------------------------------------ 5. 深色主题
    const dark = await openPage(browser, { query: "theme=dark", hash: "/research/600519", port });
    await dark.page.waitForSelector("text=财务事实", { timeout: 40000 });
    await dark.page.waitForTimeout(1200);
    const darkBg = await dark.page.evaluate(() => getComputedStyle(document.body).backgroundColor);
    report.dark = { background: darkBg, overflow: await overflow(dark.page) };
    if (report.dark.overflow) problems.push("深色 600519 页面横向溢出");
    await dark.page.screenshot({ path: join(outDir, "03_600519_dark.png"), fullPage: true });

    // ------------------------------------------------------------ 6. 小窗口
    const small = await openPage(browser, {
      hash: "/research/600519",
      port,
      viewport: { width: 420, height: 860 },
    });
    await small.page.waitForSelector("text=财务事实", { timeout: 40000 });
    await small.page.waitForTimeout(1200);
    report.small = { overflow: await overflow(small.page) };
    if (report.small.overflow) problems.push("420px 小窗口横向溢出");
    await small.page.screenshot({ path: join(outDir, "04_600519_small.png"), fullPage: true });

    // ------------------------------------------------------------ 7. 未覆盖代码
    const uncovered = await openPage(browser, { hash: "/research/123456", port });
    await uncovered.page.waitForSelector("text=财务事实", { timeout: 40000 });
    await uncovered.page.waitForTimeout(1200);
    const uncoveredText = (await uncovered.page.textContent("body")) ?? "";
    report.uncovered = {
      showsUncovered: /本地库未覆盖|本地 PIT 库未覆盖/.test(uncoveredText),
      noAdoptEps: (await uncovered.page.getByRole("button", { name: /用推算 EPS/ }).count()) === 0,
      noAdoptPrice: (await uncovered.page.getByRole("button", { name: /用参考价/ }).count()) === 0,
      warnsNoFilling: /不会用行业均值|不会用演示数据/.test(uncoveredText),
    };
    for (const [key, value] of Object.entries(report.uncovered)) {
      if (value !== true) problems.push(`未覆盖页缺少：${key}`);
    }
    await uncovered.page.screenshot({ path: join(outDir, "05_uncovered.png"), fullPage: true });

    // ------------------------------------------------------------ 8. ETF 不显示工业 PE 模型
    const etf = await openPage(browser, { hash: "/research/159516", port });
    await etf.page.waitForTimeout(2500);
    const etfText = (await etf.page.textContent("body")) ?? "";
    report.etf = { noWorkbench: !/三情景估值草稿/.test(etfText) };
    if (!report.etf.noWorkbench) problems.push("ETF 页面仍显示工业 PE 三情景模型");
    await etf.page.screenshot({ path: join(outDir, "06_etf.png"), fullPage: true });

    // ------------------------------------------------------------ 9. 研究索引入口
    const index = await openPage(browser, { hash: "/research", port });
    await index.page.waitForSelector("text=打开单公司错价研究", { timeout: 30000 });
    await index.page.getByLabel("股票六位代码").fill("600519");
    await index.page.getByRole("button", { name: "开始研究" }).click();
    await index.page.waitForSelector("text=财务事实", { timeout: 40000 });
    report.indexEntry = { navigated: /600519/.test(index.page.url()) };
    if (!report.indexEntry.navigated) problems.push("从研究索引输入代码后没有进入详情页");
    await index.page.screenshot({ path: join(outDir, "07_index_entry.png"), fullPage: true });

    for (const [name, bundle] of Object.entries({ live, dark, small, uncovered, etf, index })) {
      if (bundle.consoleErrors.length) {
        problems.push(...bundle.consoleErrors.map((message) => `${name}: ${message}`));
      }
    }
    report.consoleErrors = [live, dark, small, uncovered, etf, index].flatMap((b) => b.consoleErrors);
    report.failedRequests = [live, dark, small, uncovered, etf, index].flatMap((b) => b.failedRequests);
    report.failedByPage = {
      live: live.failedRequests, dark: dark.failedRequests, small: small.failedRequests,
      uncovered: uncovered.failedRequests, etf: etf.failedRequests, index: index.failedRequests,
    };
  } finally {
    await browser.close();
    child.kill("SIGTERM");
  }

  writeFileSync(join(outDir, "report.json"), JSON.stringify(report, null, 2));
  console.log(JSON.stringify({ problems, report }, null, 2));
  if (problems.length) process.exitCode = 1;
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
