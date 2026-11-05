/**
 * Manual, non-PIT valuation worksheet. All numeric inputs come from the operator.
 * This is NOT a statement of intrinsic value or evidence of mispricing.
 * It deliberately refuses to manufacture missing profit, share count or prices.
 */
export type ScenarioName = "bear" | "base" | "bull";

export interface ValuationWorksheetInput {
  price: string;
  bearEps: string;
  bearPe: string;
  baseEps: string;
  basePe: string;
  bullEps: string;
  bullPe: string;
  reportDate: string;
  source: string;
  alternativeExplanation: string;
}

export interface ScenarioEstimate {
  name: ScenarioName;
  eps: number;
  pe: number;
  scenarioPrice: number;
  marginOfSafety: number;
}

export type WorksheetResult =
  | { status: "INSUFFICIENT_EVIDENCE"; reasons: string[]; scenarios: [] }
  | { status: "MANUAL_REVIEW"; reasons: []; scenarios: ScenarioEstimate[]; discountToBase: number };

export const EMPTY_WORKSHEET: ValuationWorksheetInput = {
  price: "", bearEps: "", bearPe: "", baseEps: "", basePe: "", bullEps: "",
  bullPe: "", reportDate: "", source: "", alternativeExplanation: "",
};

function positiveNumber(text: string): number | null {
  if (!text.trim()) return null;
  const value = Number(text);
  return Number.isFinite(value) && value > 0 ? value : null;
}

export function calculateWorksheet(input: ValuationWorksheetInput): WorksheetResult {
  const required = [
    ["市场价格", input.price], ["悲观情景每股收益", input.bearEps], ["悲观情景市盈率", input.bearPe],
    ["基准情景每股收益", input.baseEps], ["基准情景市盈率", input.basePe],
    ["乐观情景每股收益", input.bullEps], ["乐观情景市盈率", input.bullPe],
  ] as const;

  const reasons: string[] = [];
  const numbers = required.map(([label, value]) => {
    const n = positiveNumber(value);
    if (n === null) reasons.push(`${label}必须是大于零的有限数字，缺失不能按零处理`);
    return n;
  });

  if (!/^\d{4}-\d{2}-\d{2}$/.test(input.reportDate) ||
      Number.isNaN(Date.parse(input.reportDate)) ||
      new Date(input.reportDate).toISOString().slice(0, 10) !== input.reportDate) {
    reasons.push("请填写有效的数据或财报日期（YYYY-MM-DD）");
  }
  if (!input.source.trim()) reasons.push("必须注明财务数字与价格的来源或手工录入依据");
  if (!input.alternativeExplanation.trim()) reasons.push("必须记录至少一项反方解释或价值陷阱风险");
  if (reasons.length) return { status: "INSUFFICIENT_EVIDENCE", reasons, scenarios: [] };

  const [price, bearEps, bearPe, baseEps, basePe, bullEps, bullPe] = numbers as number[];
  const entries: [ScenarioName, number, number][] = [
    ["bear", bearEps, bearPe], ["base", baseEps, basePe], ["bull", bullEps, bullPe],
  ];
  const scenarios: ScenarioEstimate[] = entries.map(([name, eps, pe]) => {
    const scenarioPrice = eps * pe;
    return { name, eps, pe, scenarioPrice, marginOfSafety: 1 - price / scenarioPrice };
  });
  if (scenarios.some((item) => !Number.isFinite(item.scenarioPrice) || item.scenarioPrice <= 0) ||
      scenarios[0].scenarioPrice > scenarios[1].scenarioPrice ||
      scenarios[1].scenarioPrice > scenarios[2].scenarioPrice) {
    return {
      status: "INSUFFICIENT_EVIDENCE",
      reasons: ["情景估值需要满足：悲观 ≤ 基准 ≤ 乐观，且价格计算有限、为正"],
      scenarios: [],
    };
  }
  return {
    status: "MANUAL_REVIEW", reasons: [], scenarios,
    discountToBase: 1 - price / scenarios[1].scenarioPrice,
  };
}
