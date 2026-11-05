import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  adoptableEps,
  adoptablePrice,
  adoptSourceNote,
  COVERAGE_LABEL,
  kindLabel,
  type CompanyPanel,
} from "../src/lib/company.ts";

function panel(overrides: Partial<CompanyPanel> = {}): CompanyPanel {
  return {
    symbol: "600519",
    name: "贵州茅台",
    as_of: "2026-11-05",
    coverage: "COVERED",
    period: {
      end: "2025-12-31",
      announced_at: "2026-04-17",
      available_from: "2026-04-20",
      date_confidence: "exact",
      date_confidence_label: "公告日明确（供应商披露日）",
      source: "baostock",
      age_days: 309,
    },
    fields: [],
    warnings: [],
    model: { pe_applicable: true, reason: null, prefill_eps: 65.736665 },
    price: { value: 1445.6, source: "腾讯财经", is_stale: false },
    ...overrides,
  };
}

describe("company facts panel cannot quietly promote assumptions to facts", () => {
  it("only offers EPS when coverage and the PE model are both usable", () => {
    assert.equal(adoptableEps(panel()), 65.736665);
    assert.equal(adoptableEps(panel({ coverage: "UNCOVERED" })), null);
    assert.equal(adoptableEps(panel({ model: { pe_applicable: false, reason: "亏损", prefill_eps: null } })), null);
    assert.equal(adoptableEps(null), null);
  });

  it("refuses to offer a stale or missing reference price", () => {
    assert.equal(adoptablePrice(panel()), 1445.6);
    assert.equal(adoptablePrice(panel({ price: { value: 1445.6, is_stale: true } })), null);
    assert.equal(adoptablePrice(panel({ price: { value: null } })), null);
    assert.equal(adoptablePrice(null), null);
  });

  it("writes the derivation into the source field instead of hiding it", () => {
    const note = adoptSourceNote(panel());
    assert.match(note, /EPS：本地 PIT 库推算/);
    assert.match(note, /价格：腾讯财经/);
    assert.match(note, /手工假设/);
  });

  it("labels derived and unknown values differently from third-party facts", () => {
    assert.equal(kindLabel("fact"), "第三方事实");
    assert.equal(kindLabel("derived"), "推算");
    assert.equal(kindLabel("unknown"), "未知");
    assert.equal(COVERAGE_LABEL.UNAVAILABLE, "研究库不可用");
  });
});
