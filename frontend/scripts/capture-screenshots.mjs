/**
 * Screenshot harness for the v3 prototype review package.
 *
 * Runs Chromium against the *built, single-file* artifact over the file:// protocol —
 * i.e. exactly the way the owner will open it by double-clicking. That makes this run
 * double as the file:// verification (05 §F: "严禁空口证明").
 *
 * Output: artifacts/design-review/*.png plus a machine-readable report.
 */

import { chromium } from "@playwright/test";
import { mkdirSync, writeFileSync, existsSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const frontend = resolve(here, "..");
const distIndex = join(frontend, "dist", "index.html");
const outDir = resolve(frontend, "..", "artifacts", "design-review");

if (!existsSync(distIndex)) {
  console.error("dist/index.html 不存在，请先运行 npm run build");
  process.exit(1);
}
mkdirSync(outDir, { recursive: true });

const base = `file://${distIndex}`;
const url = (query, hash = "#/today") => `${base}?${query}${hash}`;

const unexpected = [];

async function main() {
  const browser = await chromium.launch();
  const report = [];

  async function shoot(name, { query, hash, viewport, before } = {}) {
    const context = await browser.newContext({
      viewport: viewport ?? { width: 1440, height: 900 },
      deviceScaleFactor: 2,
      colorScheme: "light",
      reducedMotion: "no-preference",
    });
    const page = await context.newPage();
    const problems = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") problems.push(`console.error: ${msg.text()}`);
    });
    page.on("pageerror", (err) => problems.push(`pageerror: ${err.message}`));

    await page.goto(url(query, hash), { waitUntil: "load" });
    await page.waitForSelector('nav[aria-label="工作空间页面"]', { timeout: 15000 });
    await page.waitForTimeout(320);

    if (before) await before(page);

    const overflow = await page.evaluate(() => {
      const el = document.documentElement;
      return { scrollWidth: el.scrollWidth, innerWidth: window.innerWidth };
    });
    if (overflow.scrollWidth > overflow.innerWidth + 1) {
      problems.push(`横向溢出: scrollWidth=${overflow.scrollWidth} > innerWidth=${overflow.innerWidth}`);
    }

    const target = join(outDir, `${name}.png`);
    await page.screenshot({ path: target, fullPage: false });

    report.push({
      name,
      url: url(query, hash),
      viewport: viewport ?? { width: 1440, height: 900 },
      horizontalOverflow: overflow.scrollWidth > overflow.innerWidth + 1,
      problems,
    });
    if (problems.length) unexpected.push({ name, problems });

    await context.close();
    console.log(`  ✓ ${name}.png`);
  }

  const W1440 = { width: 1440, height: 900 };

  console.log("截图中 …");
  await shoot("01_today_light_1440", { query: "theme=light&scenario=event_found", viewport: W1440 });
  await shoot("02_today_dark_1440", { query: "theme=dark&scenario=event_found", viewport: W1440 });
  await shoot("03_portfolio_light_1440", { query: "theme=light&scenario=healthy", hash: "#/holdings", viewport: W1440 });
  await shoot("04_research_light_1440", {
    query: "theme=light&scenario=event_found",
    hash: "#/research/000538",
    viewport: W1440,
  });
  await shoot("05_opportunities_dark_1440", {
    query: "theme=dark&scenario=healthy",
    hash: "#/opportunities",
    viewport: W1440,
  });
  await shoot("06_review_dark_1440", { query: "theme=dark&scenario=healthy", hash: "#/review", viewport: W1440 });

  await shoot("07_sidebar_collapsed", {
    query: "theme=light&scenario=event_found",
    viewport: W1440,
    before: async (page) => {
      await page.click('button[aria-label="折叠或展开侧边栏"]');
      await page.waitForTimeout(320);
    },
  });

  await shoot("08_search_palette", {
    query: "theme=light&scenario=event_found",
    viewport: W1440,
    before: async (page) => {
      await page.click('button[aria-label="全局搜索"]');
      await page.waitForSelector('[role="dialog"][aria-label="全局搜索与命令"]');
      await page.fill('input[placeholder^="搜索证券"]', "云");
      await page.waitForTimeout(220);
    },
  });

  await shoot("09_data_failed", { query: "theme=light&scenario=source_outage", viewport: W1440 });
  await shoot("10_data_stale", { query: "theme=light&scenario=source_outage", hash: "#/holdings", viewport: W1440 });
  await shoot("11_missing_account", { query: "theme=light&scenario=screenshot_only", viewport: W1440 });
  await shoot("12_notification_drawer", {
    query: "theme=light&scenario=event_found",
    viewport: W1440,
    before: async (page) => {
      await page.click('button[aria-label^="通知"]');
      await page.waitForSelector('aside[aria-labelledby="notifications-title"]');
      await page.waitForTimeout(220);
    },
  });

  // Responsive widths (UI-06)
  await shoot("13_today_1280_light", {
    query: "theme=light&scenario=event_found",
    viewport: { width: 1280, height: 800 },
  });
  await shoot("14_today_1728_light", {
    query: "theme=light&scenario=event_found",
    viewport: { width: 1728, height: 1080 },
  });
  await shoot("15_research_etf_dark", {
    query: "theme=dark&scenario=event_found",
    hash: "#/research/159567",
    viewport: W1440,
  });
  await shoot("16_settings_diagnostics", {
    query: "theme=light&scenario=source_outage",
    hash: "#/settings",
    viewport: W1440,
    before: async (page) => {
      await page.click('nav[aria-label="设置分区"] button:has-text("技术诊断")');
      await page.waitForTimeout(220);
    },
  });
  await shoot("17_duplicate_event_light", { query: "theme=light&scenario=duplicate_event", viewport: W1440 });
  await shoot("18_security_drawer", {
    query: "theme=light&scenario=healthy",
    hash: "#/holdings",
    viewport: W1440,
    before: async (page) => {
      await page.click('tbody button:has-text("云南白药")');
      await page.waitForSelector('aside[aria-labelledby="security-title"]');
      await page.waitForTimeout(220);
    },
  });

  // ---------------------------------------------------------------------------
  // Regression check for the reported bug: "查看证据来源" must open a real page.
  // 05 §RESEARCH-10 forbids emitting URLs that cannot be opened.
  // ---------------------------------------------------------------------------
  async function verifyEvidenceLinksOpen() {
    const context = await browser.newContext({ viewport: W1440 });
    const page = await context.newPage();
    await page.goto(url("theme=light&scenario=event_found", "#/today"), { waitUntil: "load" });
    await page.waitForSelector('nav[aria-label="工作空间页面"]');

    // 1) the evidence link on the priority card
    const [evidenceTab] = await Promise.all([
      context.waitForEvent("page", { timeout: 10000 }),
      page.click('a:has-text("原文")'),
    ]);
    await evidenceTab.waitForLoadState("load");
    const evidenceUrl = evidenceTab.url();
    const evidenceTitle = await evidenceTab.title();
    const evidenceHeading = await evidenceTab.textContent("h1");
    const opensRealFile = evidenceUrl.includes("evidence/") && !evidenceUrl.includes(".invalid");
    const looksLikeRecording = /录制素材/.test(evidenceTitle + (evidenceHeading ?? ""));
    const backHref = await evidenceTab.getAttribute("a.back", "href");
    const backResolves = backHref === "../index.html";
    await evidenceTab.screenshot({ path: join(outDir, "19_evidence_source_page.png"), fullPage: true });
    await evidenceTab.close();

    // 2) the same link inside the notification drawer
    await page.click('button[aria-label^="通知"]');
    await page.waitForSelector('aside[aria-labelledby="notifications-title"]');
    const [notifTab] = await Promise.all([
      context.waitForEvent("page", { timeout: 10000 }),
      page.click('aside[aria-labelledby="notifications-title"] a:has-text("查看证据来源")'),
    ]);
    await notifTab.waitForLoadState("load");
    const notifUrl = notifTab.url();
    await notifTab.close();

    const problems = [];
    if (!opensRealFile) problems.push(`证据链接指向无效地址: ${evidenceUrl}`);
    if (!looksLikeRecording) problems.push(`证据页内容不像录制素材页: ${evidenceTitle}`);
    if (!notifUrl.includes("evidence/")) problems.push(`通知抽屉里的证据链接无效: ${notifUrl}`);
    if (!backResolves) problems.push(`证据页返回链接无法回到主界面: ${backHref}`);

    report.push({
      name: "evidence-link-opens",
      url: evidenceUrl,
      viewport: W1440,
      horizontalOverflow: false,
      problems,
    });
    if (problems.length) unexpected.push({ name: "evidence-link-opens", problems });
    console.log(problems.length ? "  ✗ evidence link" : `  ✓ evidence link -> ${evidenceUrl}`);

    await context.close();
  }

  await verifyEvidenceLinksOpen();

  await browser.close();

  const summary = {
    generatedAt: new Date().toISOString(),
    artifact: "frontend/dist/index.html (single-file, file://)",
    screenshots: report.filter((r) => r.name !== "evidence-link-opens").length,
    checks: report.length,
    withProblems: unexpected.length,
    details: report,
  };
  writeFileSync(join(outDir, "capture-report.json"), JSON.stringify(summary, null, 2), "utf8");

  console.log(`\n共 ${report.length} 张截图 -> ${outDir}`);
  if (unexpected.length) {
    console.error(`\n发现 ${unexpected.length} 个问题：`);
    for (const u of unexpected) {
      console.error(`  ${u.name}:`);
      for (const p of u.problems) console.error(`    - ${p}`);
    }
    process.exitCode = 1;
  } else {
    console.log("没有 console 错误、页面异常或横向溢出。");
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
