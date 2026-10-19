/**
 * The single data-access contract every client implements.
 *
 * Pages read through `api` (src/api/client.ts) only, so swapping the fixture adapter
 * for the live loopback bridge is a one-line change with no page rewrites.
 */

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
  ScenarioKey,
  WatchItem,
} from "../types";

export type ApiMode = "design_fixture" | "live_backend" | "backend_unavailable";

export interface ApiClient {
  /** `design_fixture` = static demo (file:// prototype). `live_backend` = local Python bridge. */
  readonly mode: ApiMode;
  /** GET /health */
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
  /** GET /api/quotes — display-only intraday reference prices, never a valuation input. */
  getQuotes(symbols: string[], force?: boolean): Promise<QuoteBoard>;
  /** Full snapshot used for first paint; mirrors a single BFF aggregation call. */
  getSnapshot(scenario: ScenarioKey): Promise<AppData>;
}
