/**
 * Pure-function tests for the quote board.
 *
 * The two rules worth guarding: A-share colour convention (up = red, down = green) and
 * "an unknown amount is not zero". Polling cadence is pinned so a later refactor cannot
 * turn a 5-minute idle poll into a 60-second network hammer outside trading hours.
 */

import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { EM_DASH } from "../src/lib/format.ts";
import {
  HEADLINE_INDEXES,
  assetTypeLabel,
  changeToneClass,
  formatAmount,
  formatQuotePrice,
  marketStateTone,
  pollIntervalMs,
  quoteSymbolsFromData,
} from "../src/lib/quotes.ts";

describe("A-share colour convention", () => {
  it("up is red, down is green, flat is neutral", () => {
    assert.equal(changeToneClass(0.0123), "text-up");
    assert.equal(changeToneClass(-0.0123), "text-down");
    assert.equal(changeToneClass(0), "text-text-secondary");
    assert.equal(changeToneClass(null), "text-text-secondary");
  });
});

describe("unknown values never become zero", () => {
  it("formatAmount keeps the em-dash", () => {
    for (const value of [null, undefined, NaN]) assert.equal(formatAmount(value), EM_DASH);
  });

  it("formatQuotePrice keeps the em-dash", () => {
    for (const value of [null, undefined, NaN]) assert.equal(formatQuotePrice(value), EM_DASH);
  });

  it("formats CNY turnover in 亿 / 万", () => {
    assert.equal(formatAmount(3_359_730_000), "33.60 亿");
    assert.equal(formatAmount(221_110_000), "2.21 亿");
    assert.equal(formatAmount(12_345), "1.23 万");
    assert.equal(formatAmount(999), "999");
  });
});

describe("quote symbols", () => {
  it("deduplicates holdings/watchlist and appends the three indexes last", () => {
    const symbols = quoteSymbolsFromData({
      holdings: [{ symbol: "600519" }, { symbol: "159567" }],
      watchlist: [{ symbol: "600519" }, { symbol: "300750" }],
    });
    assert.deepEqual(symbols, ["600519", "159567", "300750", ...HEADLINE_INDEXES]);
  });
});

describe("polling cadence", () => {
  it("polls every minute only while trading or in the opening auction", () => {
    assert.equal(pollIntervalMs("trading"), 60_000);
    assert.equal(pollIntervalMs("auction"), 60_000);
    assert.equal(pollIntervalMs("lunch"), 300_000);
    assert.equal(pollIntervalMs("closed"), 300_000);
    assert.equal(pollIntervalMs("weekend"), 300_000);
  });
});

describe("labels", () => {
  it("maps asset types", () => {
    assert.equal(assetTypeLabel("index"), "指数");
    assert.equal(assetTypeLabel("etf"), "ETF");
    assert.equal(assetTypeLabel("stock"), "股票");
  });

  it("only trading is green", () => {
    assert.equal(marketStateTone("trading"), "ok");
    assert.equal(marketStateTone("lunch"), "info");
    assert.equal(marketStateTone("closed"), "info");
  });
});
