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
import type {
  Account,
  AppData,
  DecisionRecord,
  HealthSummary,
  Holding,
  MarketEvent,
  NotificationItem,
  OpportunityCandidate,
  ResearchDossier,
  ScenarioKey,
  WatchItem,
} from "../types";

export interface ApiClient {
  readonly mode: "design_fixture";
  /** GET /api/health */
  getHealth(scenario: ScenarioKey): Promise<HealthSummary>;
  /** GET /api/accounts */
  getAccounts(scenario: ScenarioKey): Promise<Account[]>;
  /** GET /api/holdings */
  getHoldings(scenario: ScenarioKey): Promise<Holding[]>;
  /** GET /api/watchlist */
  getWatchlist(scenario: ScenarioKey): Promise<WatchItem[]>;
  /** GET /api/events */
  getEvents(scenario: ScenarioKey): Promise<MarketEvent[]>;
  /** GET /api/research/:id */
  getResearch(scenario: ScenarioKey, symbol: string): Promise<ResearchDossier | null>;
  /** GET /api/opportunities */
  getOpportunities(scenario: ScenarioKey): Promise<OpportunityCandidate[]>;
  /** GET /api/decisions */
  getDecisions(scenario: ScenarioKey): Promise<DecisionRecord[]>;
  /** GET /api/notifications */
  getNotifications(scenario: ScenarioKey): Promise<NotificationItem[]>;
  /** Full snapshot used for first paint; mirrors a single BFF aggregation call. */
  getSnapshot(scenario: ScenarioKey): Promise<AppData>;
}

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
  getSnapshot: (s) => withLatency(buildScenario(s)),
};

/**
 * Which client the app uses. Kept as a single switch so a future
 * `httpClient` (FastAPI at 127.0.0.1) can be selected by env without touching pages.
 */
export const api: ApiClient = fixtureClient;
