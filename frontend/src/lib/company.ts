/**
 * 单公司财务事实面板的类型与纯函数。
 *
 * 这里只做「能不能采用某个值」的判断，不做任何估值计算：
 * - 覆盖率不是 COVERED 时，不提供任何自动填入；
 * - 推算值永远标记 derived，不能当成已核验事实；
 * - 过期行情不提供「一键填入」，避免把旧价格当成当前价格。
 */

export type Coverage = "COVERED" | "UNCOVERED" | "UNAVAILABLE";
export type FieldKind = "fact" | "derived" | "unknown";

export interface CompanyField {
  key: string;
  label: string;
  value: number | null;
  display: string | null;
  unit: string;
  kind: FieldKind;
  note?: string | null;
}

export interface CompanyPeriod {
  end: string;
  announced_at: string | null;
  available_from: string;
  date_confidence: string;
  date_confidence_label: string;
  source: string;
  age_days: number;
}

export interface CompanyPrice {
  value: number | null;
  source?: string;
  quote_time?: string;
  fetched_at?: string;
  is_stale?: boolean;
  stale_reason?: string | null;
  market_state_label?: string;
  notice?: string;
  reason?: string;
}

export interface CompanyPanel {
  symbol: string;
  name: string | null;
  as_of: string;
  coverage: Coverage;
  coverage_note?: string | null;
  period: CompanyPeriod | null;
  fields: CompanyField[];
  warnings: string[];
  model: {
    pe_applicable: boolean;
    reason: string | null;
    prefill_eps: number | null;
    eps_note?: string;
  };
  price?: CompanyPrice;
  source_note?: string;
}

export const COVERAGE_LABEL: Record<Coverage, string> = {
  COVERED: "本地库已覆盖",
  UNCOVERED: "本地库未覆盖",
  UNAVAILABLE: "研究库不可用",
};

/** 只有已覆盖、且模型适用时才允许把 EPS 填进基准情景。 */
export function adoptableEps(panel: CompanyPanel | null): number | null {
  if (!panel || panel.coverage !== "COVERED") return null;
  if (!panel.model.pe_applicable) return null;
  const eps = panel.model.prefill_eps;
  return typeof eps === "number" && Number.isFinite(eps) && eps > 0 ? eps : null;
}

/** 过期或缺失的参考价不允许一键填入。 */
export function adoptablePrice(panel: CompanyPanel | null): number | null {
  const price = panel?.price;
  if (!price || price.is_stale) return null;
  const value = price.value;
  return typeof value === "number" && Number.isFinite(value) && value > 0 ? value : null;
}

export function kindLabel(kind: FieldKind): string {
  if (kind === "fact") return "第三方事实";
  if (kind === "derived") return "推算";
  return "未知";
}

/** 采用事实时写进「数据来源」的说明，避免把系统推算伪装成用户原始资料。 */
export function adoptSourceNote(panel: CompanyPanel): string {
  const parts = ["EPS：本地 PIT 库推算（EPS TTM × 期末股本）"];
  const price = panel.price;
  if (price?.source) parts.push(`价格：${price.source}盘中参考价`);
  parts.push("其余参数为手工假设");
  return parts.join("；");
}
