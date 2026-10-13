/**
 * Pure-function tests for the formatting layer.
 *
 * The rule under guard is the project's hardest constraint: **an unknown value is never
 * turned into a number**. `formatMoney(null)` must print the em-dash placeholder, never
 * `¥0.00`; a missing timestamp must print the em-dash, never "刚刚". If someone "fixes" a
 * blank cell by defaulting to zero, these tests go red.
 *
 * Runs on the Node built-in test runner with native type stripping — no test framework is
 * added to the project. Deliberately placed outside `tsconfig.json`'s `include` so the
 * production `npm run typecheck` gate is unaffected by the missing @types/node.
 *
 *   npm run test
 */

import assert from "node:assert/strict";
import { describe, it } from "node:test";

import {
  EM_DASH,
  UNKNOWN,
  formatDate,
  formatDateTime,
  formatMoney,
  formatMoneyCompact,
  formatNumber,
  formatPercent,
  formatQuantity,
  formatSignedPercent,
  relativeFrom,
} from "../src/lib/format.ts";

describe("unknown values never become numbers", () => {
  const unknown = [null, undefined, NaN] as const;

  it("formatMoney shows the em-dash, never ¥0.00", () => {
    for (const value of unknown) assert.equal(formatMoney(value), EM_DASH);
  });

  it("formatMoneyCompact shows the em-dash", () => {
    for (const value of unknown) assert.equal(formatMoneyCompact(value), EM_DASH);
  });

  it("formatNumber / formatQuantity / formatPercent show the em-dash", () => {
    for (const value of unknown) {
      assert.equal(formatNumber(value), EM_DASH);
      assert.equal(formatQuantity(value), EM_DASH);
      assert.equal(formatPercent(value), EM_DASH);
      assert.equal(formatSignedPercent(value), EM_DASH);
    }
  });

  it("a zero is a real value and is still printed", () => {
    assert.equal(formatMoney(0), "¥0.00");
    assert.equal(formatPercent(0), "0.0%");
  });
});

describe("money", () => {
  it("puts the sign before the currency symbol", () => {
    assert.equal(formatMoney(-1776.47), "-¥1,776.47");
    assert.equal(formatMoney(30561.1), "¥30,561.10");
  });

  it("keeps two decimals on a whole number", () => {
    assert.equal(formatMoney(359.7), "¥359.70");
  });

  it("compacts to 万 above 10,000 and 亿 above 100,000,000", () => {
    assert.equal(formatMoneyCompact(40610), "¥4.06万");
    assert.equal(formatMoneyCompact(123_456_789), "¥1.23亿");
    assert.equal(formatMoneyCompact(-40610), "-¥4.06万");
  });
});

describe("percentages follow the A-share sign convention", () => {
  it("signed form always carries an explicit + for gains", () => {
    assert.equal(formatSignedPercent(0.0123), "+1.23%");
    assert.equal(formatSignedPercent(-0.0456), "-4.56%");
  });

  it("unsigned form has no stray sign", () => {
    assert.equal(formatPercent(0.1234, 1), "12.3%");
    assert.equal(formatPercent(-0.1234, 1), "-12.3%");
  });
});

describe("timestamps", () => {
  // Pinned to Asia/Shanghai by the `test` script: the app formats *local* time for a
  // GMT+8 user, so these assertions would otherwise depend on the machine's timezone.
  it("formats an ISO instant to the minute", () => {
    assert.equal(formatDateTime("2026-10-09T18:10:00+08:00"), "2026-10-09 18:10");
    assert.equal(formatDate("2026-10-09T18:10:00+08:00"), "2026-10-09");
  });

  it("an unparseable or missing timestamp is not a time", () => {
    assert.equal(formatDateTime(null), EM_DASH);
    assert.equal(formatDateTime(""), EM_DASH);
    assert.equal(formatDateTime("not-a-date"), EM_DASH);
    assert.equal(formatDate(undefined), EM_DASH);
  });

  it("a missing timestamp is never described as 刚刚", () => {
    assert.equal(relativeFrom(null), "时间未知");
    assert.equal(relativeFrom("nonsense"), "时间未知");
  });

  it("relative age is expressed in Chinese units, including the rounding boundaries", () => {
    const now = new Date("2026-10-13T12:00:00+08:00");
    // Math.round is applied to whole minutes, so the 刚刚/分钟 boundary sits at 30s.
    assert.equal(relativeFrom("2026-10-13T11:59:40+08:00", now), "刚刚");
    assert.equal(relativeFrom("2026-10-13T11:59:20+08:00", now), "1 分钟前");
    assert.equal(relativeFrom("2026-10-13T11:30:00+08:00", now), "30 分钟前");
    // Boundary between hours and days sits at 48h.
    assert.equal(relativeFrom("2026-10-13T09:00:00+08:00", now), "3 小时前");
    assert.equal(relativeFrom("2026-10-11T13:00:00+08:00", now), "47 小时前");
    assert.equal(relativeFrom("2026-10-11T12:00:00+08:00", now), "2 天前");
  });
});

describe("sentinel labels stay stable", () => {
  it("em dash and 未知 are the shared placeholders", () => {
    assert.equal(EM_DASH, "—");
    assert.equal(UNKNOWN, "未知");
  });
});
