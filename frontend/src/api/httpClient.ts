/**
 * Live backend client.
 *
 * Talks to the local Python bridge (investment_os.api) over 127.0.0.1. The port and
 * per-session token are injected by the Tauri Rust layer into
 * `window.__INVESTMENT_OS_BRIDGE__` before the page loads. A developer can point a
 * plain browser at the same bridge with the VITE_BRIDGE_* variables below.
 *
 * Nothing here recomputes money: every figure is produced by the Python ledger.
 */

import type { ApiClient } from "./contract";
import type {
  Account,
  AppData,
  DecisionRecord,
  HealthSummary,
  Holding,
  MarketEvent,
  NotificationItem,
  OpportunityCandidate,
  QuoteBoard,
  ResearchDossier,
  WatchItem,
} from "../types";

export interface BridgeConfig {
  baseUrl: string;
  token: string;
  /** Where the bridge said its database lives (shown in the diagnostics view). */
  db?: string;
}

declare global {
  interface Window {
    __INVESTMENT_OS_BRIDGE__?: { port: number; token: string; db?: string };
    /** Set by the desktop shell even when the bridge failed to start. */
    __INVESTMENT_OS_DESKTOP__?: boolean;
  }
}

export interface BridgeResolution {
  mode: "live_backend" | "backend_unavailable" | "design_fixture";
  config: BridgeConfig | null;
}

/**
 * Decide where data comes from.
 *
 *   1. A desktop build always injects `__INVESTMENT_OS_DESKTOP__`. If the bridge config
 *      is missing there, the honest answer is "backend unavailable" — NEVER a silent
 *      fall back to demo numbers, which would look like real holdings.
 *   2. A browser dev session can supply VITE_BRIDGE_PORT/TOKEN.
 *   3. Otherwise this is the static file:// design prototype, which uses fixtures.
 */
export function resolveBridge(): BridgeResolution {
  const injected = typeof window !== "undefined" ? window.__INVESTMENT_OS_BRIDGE__ : undefined;
  if (injected && injected.port && injected.token) {
    return {
      mode: "live_backend",
      config: { baseUrl: `http://127.0.0.1:${injected.port}`, token: injected.token, db: injected.db },
    };
  }
  const devPort = import.meta.env.VITE_BRIDGE_PORT as string | undefined;
  const devToken = import.meta.env.VITE_BRIDGE_TOKEN as string | undefined;
  if (devPort && devToken) {
    return { mode: "live_backend", config: { baseUrl: `http://127.0.0.1:${devPort}`, token: devToken } };
  }
  if (typeof window !== "undefined" && window.__INVESTMENT_OS_DESKTOP__) {
    return { mode: "backend_unavailable", config: null };
  }
  return { mode: "design_fixture", config: null };
}

/** A recoverable connection problem (sidecar not up yet, killed, or refused). */
export class BridgeError extends Error {
  constructor(message: string, readonly status?: number) {
    super(message);
    this.name = "BridgeError";
  }

  /** True when retrying could plausibly succeed (service down rather than data bad). */
  get retryable(): boolean {
    return this.status === undefined || this.status >= 500;
  }
}

async function get<T>(config: BridgeConfig, path: string): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${config.baseUrl}${path}`, {
      headers: { "x-investment-os-token": config.token },
    });
  } catch {
    throw new BridgeError("无法连接本地数据服务");
  }
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const body = (await response.json()) as { error?: string; detail?: string };
      detail = body.error ?? body.detail ?? detail;
    } catch {
      /* non-JSON error body */
    }
    throw new BridgeError(detail, response.status);
  }
  return (await response.json()) as T;
}

/**
 * Block until the local Python service answers, so the app shows "正在连接本地数据服务…"
 * instead of a blank window. Startup is the one time a retry loop is exactly right.
 */
export async function waitForBridge(config: BridgeConfig, timeoutMs = 20000): Promise<void> {
  const deadline = Date.now() + timeoutMs;
  let lastError: BridgeError | null = null;
  while (Date.now() < deadline) {
    try {
      await get(config, "/health");
      return;
    } catch (error) {
      if (error instanceof BridgeError && !error.retryable) throw error;
      lastError = error instanceof BridgeError ? error : new BridgeError(String(error));
      await new Promise((resolve) => setTimeout(resolve, 400));
    }
  }
  throw lastError ?? new BridgeError("本地数据服务启动超时");
}

/** A client used when the desktop shell could not start the bridge at all. */
export function createUnavailableClient(reason: string): ApiClient {
  const fail = () => Promise.reject(new BridgeError(reason));
  return {
    mode: "backend_unavailable",
    getHealth: fail,
    getAccounts: fail,
    getHoldings: fail,
    getWatchlist: fail,
    getEvents: fail,
    getResearch: fail,
    getOpportunities: fail,
    getDecisions: fail,
    getNotifications: fail,
    getQuotes: fail,
    getSnapshot: fail,
  } as ApiClient;
}

export function createHttpClient(config: BridgeConfig): ApiClient {
  return {
    mode: "live_backend",
    getHealth: (s) => get<HealthSummary>(config, `/api/health?scenario=${s}`),
    getAccounts: () => get<Account[]>(config, "/api/accounts"),
    getHoldings: () => get<Holding[]>(config, "/api/holdings"),
    getWatchlist: () => get<WatchItem[]>(config, "/api/watchlist"),
    getEvents: () => get<MarketEvent[]>(config, "/api/events"),
    getResearch: (_s, symbol) => get<ResearchDossier | null>(config, `/api/research/${encodeURIComponent(symbol)}`),
    getOpportunities: () => get<OpportunityCandidate[]>(config, "/api/opportunities"),
    getDecisions: () => get<DecisionRecord[]>(config, "/api/decisions"),
    getNotifications: () => get<NotificationItem[]>(config, "/api/notifications"),
    getQuotes: (symbols, force = false) =>
      get<QuoteBoard>(
        config,
        `/api/quotes?symbols=${encodeURIComponent(symbols.join(","))}&force=${force ? "true" : "false"}`,
      ),
    getSnapshot: (s) => get<AppData>(config, `/api/snapshot?scenario=${s}`),
  };
}
