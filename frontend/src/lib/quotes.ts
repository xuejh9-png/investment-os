/**
 * Pure helpers for the intraday quote board.
 *
 * Kept out of the page component so the Node test runner can pin the rules without a
 * DOM: A-share colour convention (up = red, down = green), "unknown stays unknown",
 * and the polling cadence (60 s only while the market is actually open).
 */

import { EM_DASH } from "./format.ts";
import type { QuoteMarketState } from "../types";

export const HEADLINE_INDEXES = ["sh000001", "sz399001", "sz399006"] as const;

const TRADING_POLL_MS = 60_000;
const IDLE_POLL_MS = 300_000;

export function quoteSymbolsFromData(data: {
  holdings: { symbol: string }[];
  watchlist: { symbol: string }[];
}): string[] {
  const seen = new Set<string>();
  const ordered: string[] = [];
  for (const symbol of [
    ...data.holdings.map((h) => h.symbol),
    ...data.watchlist.map((w) => w.symbol),
    ...HEADLINE_INDEXES,
  ]) {
    if (!symbol || seen.has(symbol)) continue;
    seen.add(symbol);
    ordered.push(symbol);
  }
  return ordered;
}

/** A-share convention: 涨红跌绿; flat/unknown is neutral, never red or green. */
export function changeToneClass(changePct: number | null | undefined): string {
  if (changePct === null || changePct === undefined || Number.isNaN(changePct) || changePct === 0) {
    return "text-text-secondary";
  }
  return changePct > 0 ? "text-up" : "text-down";
}

export function formatAmount(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return EM_DASH;
  if (value >= 100_000_000) return `${(value / 100_000_000).toFixed(2)} 亿`;
  if (value >= 10_000) return `${(value / 10_000).toFixed(2)} 万`;
  return value.toFixed(0);
}

export function formatQuotePrice(price: number | null | undefined): string {
  if (price === null || price === undefined || Number.isNaN(price)) return EM_DASH;
  return price.toFixed(price < 10 ? 3 : 2);
}

export function assetTypeLabel(assetType: "stock" | "etf" | "index"): string {
  if (assetType === "index") return "指数";
  if (assetType === "etf") return "ETF";
  return "股票";
}

/** Poll every 60 s only when prices can actually move; otherwise back off to 5 min. */
export function pollIntervalMs(state: QuoteMarketState): number {
  return state === "trading" || state === "auction" ? TRADING_POLL_MS : IDLE_POLL_MS;
}

export function marketStateTone(state: QuoteMarketState): "ok" | "info" {
  return state === "trading" ? "ok" : "info";
}
