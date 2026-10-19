/**
 * Data access seam.
 *
 * The prototype reads through this module only. It implements the PRD §8 endpoint
 * shapes against the local fixture adapter, so replacing it with a `fetch()` client for
 * the future FastAPI layer is a single-file change with no page rewrites.
 *
 * Everything returned here is demo data and is flagged `is_demo`. A production client
 * MUST reject any record with `is_demo: true` when serving the official portfolio view.
 */

import { buildScenario } from "../fixtures/demo";
import type { QuoteBoard } from "../types";
import type { ApiClient } from "./contract";
import { createHttpClient, createUnavailableClient, resolveBridge } from "./httpClient";

export type { ApiClient, ApiMode } from "./contract";

function withLatency<T>(value: T, ms = 0): Promise<T> {
  if (ms <= 0) return Promise.resolve(value);
  return new Promise((resolve) => setTimeout(() => resolve(value), ms));
}

/**
 * Fixture-backed client. Deterministic and synchronous in practice; the Promise shape
 * is kept so pages already handle async loading states correctly.
 */
export const fixtureClient: ApiClient = {
  mode: "design_fixture",
  getHealth: (s) => withLatency(buildScenario(s).health),
  getAccounts: (s) => withLatency(buildScenario(s).accounts),
  getHoldings: (s) => withLatency(buildScenario(s).holdings),
  getWatchlist: (s) => withLatency(buildScenario(s).watchlist),
  getEvents: (s) => withLatency(buildScenario(s).events),
  getResearch: (s, symbol) => withLatency(buildScenario(s).research[symbol] ?? null),
  getOpportunities: (s) => withLatency(buildScenario(s).opportunities),
  getDecisions: (s) => withLatency(buildScenario(s).decisions),
  getNotifications: (s) => withLatency(buildScenario(s).notifications),
  getQuotes: () =>
    withLatency<QuoteBoard>({
      fetched_at: new Date().toISOString(),
      market_state: "closed",
      market_state_label: "未连接",
      is_trading_day: false,
      poll_after_seconds: 300,
      quotes: [],
      errors: [{ reason: "设计演示模式不提供实时行情" }],
      providers: [],
      stale_count: 0,
      served_from_cache: false,
      cache_age_seconds: 0,
      is_demo: true,
      notice: "设计演示数据；接上本地数据服务后显示盘中参考价。",
    }),
  getSnapshot: (s) => withLatency(buildScenario(s)),
};

/**
 * Which client the app uses.
 *
 *   * A desktop build injects `window.__INVESTMENT_OS_BRIDGE__` (port + token), so the
 *     app reads the real ledger through the local Python bridge.
 *   * Opened as a static file (the file:// design prototype) there is no bridge, and the
 *     app falls back to the design fixture so the UI review still works.
 *
 * Pages never see this choice — they only ever call `api`.
 */
function selectClient(): ApiClient {
  const { mode, config } = resolveBridge();
  if (mode === "live_backend" && config) return createHttpClient(config);
  if (mode === "backend_unavailable") {
    return createUnavailableClient("桌面外壳未能启动本地数据服务");
  }
  return fixtureClient;
}

export const api: ApiClient = selectClient();

/** True when the app is reading the real local ledger rather than design fixtures. */
export const isLiveBackend: boolean = api.mode !== "design_fixture";
