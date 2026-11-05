import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { calculateWorksheet, EMPTY_WORKSHEET } from "../src/lib/mispricing.ts";
import type { ValuationWorksheetInput } from "../src/lib/mispricing.ts";

const valid: ValuationWorksheetInput = {
  ...EMPTY_WORKSHEET,
  price: "50", bearEps: "3", bearPe: "10",
  baseEps: "5", basePe: "15",
  bullEps: "6", bullPe: "20",
  reportDate: "2026-11-05",
  source: "手动输入（示例，非真实财报）",
  alternativeExplanation: "利润可能下降，行业景气可能永久恶化",
};

describe("mispricing worksheet is not an unverified stock recommender", () => {
  it("calculates three independently entered scenarios and margin of safety", () => {
    const result = calculateWorksheet(valid);
    assert.equal(result.status, "MANUAL_REVIEW");
    if (result.status !== "MANUAL_REVIEW") return;
    assert.deepEqual(result.scenarios.map((s) => s.scenarioPrice), [30, 75, 120]);
    assert.ok(Math.abs(result.discountToBase - (1 - 50 / 75)) < 1e-12);
    assert.ok(Math.abs(result.scenarios[0].marginOfSafety - (1 - 50 / 30)) < 1e-12);
  });

  it("does not treat empty or nonnumeric input as zero", () => {
    for (const price of ["", " ", "NaN", "0", "-1", "Infinity", "oops"]) {
      assert.equal(calculateWorksheet({ ...valid, price }).status, "INSUFFICIENT_EVIDENCE");
    }
  });

  it("requires a source, a valid date, and a counterargument", () => {
    assert.equal(calculateWorksheet({ ...valid, source: "" }).status, "INSUFFICIENT_EVIDENCE");
    assert.equal(calculateWorksheet({ ...valid, reportDate: "2026-02-30" }).status, "INSUFFICIENT_EVIDENCE");
    assert.equal(calculateWorksheet({ ...valid, reportDate: "" }).status, "INSUFFICIENT_EVIDENCE");
    assert.equal(calculateWorksheet({ ...valid, alternativeExplanation: "" }).status, "INSUFFICIENT_EVIDENCE");
  });

  it("rejects out-of-order and unbounded scenarios", () => {
    assert.equal(calculateWorksheet({ ...valid, bearEps: "10" }).status, "INSUFFICIENT_EVIDENCE");
    assert.equal(calculateWorksheet({ ...valid, bullPe: "1e308" }).status, "INSUFFICIENT_EVIDENCE");
  });

  it("a premium cannot be shown as a discount", () => {
    const result = calculateWorksheet({ ...valid, price: "100" });
    assert.equal(result.status, "MANUAL_REVIEW");
    if (result.status === "MANUAL_REVIEW") assert.ok(result.discountToBase < 0);
  });

  it("never mutates the caller's source data", () => {
    const input = structuredClone(valid);
    calculateWorksheet(input);
    assert.deepEqual(input, valid);
  });
});
