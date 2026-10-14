/**
 * Formatting rules for the research workspace (UI Constitution §5.2).
 *
 * Hard rule: an unknown value never becomes a number. `formatMoney(null)` returns the
 * em-dash placeholder and a caller-supplied Chinese reason, so the UI can print
 * "¥ —（原因）" instead of a fabricated 0.
 */

export const EM_DASH = "—";

const cnyFormatter = new Intl.NumberFormat("zh-CN", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

const cnyCompactFormatter = new Intl.NumberFormat("zh-CN", {
  maximumFractionDigits: 0,
});

export function formatMoney(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return EM_DASH;
  // Sign goes before the currency symbol: -¥1,776.47, not ¥-1,776.47.
  const sign = value < 0 ? "-" : "";
  return `${sign}¥${cnyFormatter.format(Math.abs(value))}`;
}

/** Large amounts for KPI tiles: ¥40.6万 style, still exact about the order of magnitude. */
export function formatMoneyCompact(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return EM_DASH;
  const sign = value < 0 ? "-" : "";
  const abs = Math.abs(value);
  if (abs >= 100_000_000) return `${sign}¥${(abs / 100_000_000).toFixed(2)}亿`;
  if (abs >= 10_000) return `${sign}¥${(abs / 10_000).toFixed(2)}万`;
  return `${sign}¥${cnyCompactFormatter.format(abs)}`;
}

export function formatNumber(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) return EM_DASH;
  return value.toLocaleString("zh-CN", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

export function formatQuantity(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return EM_DASH;
  return value.toLocaleString("zh-CN", { maximumFractionDigits: 4 });
}

export function formatPercent(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) return EM_DASH;
  return `${(value * 100).toFixed(digits)}%`;
}

export function formatSignedPercent(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) return EM_DASH;
  const sign = value > 0 ? "+" : "";
  return `${sign}${(value * 100).toFixed(digits)}%`;
}

/**
 * Renders `2026-10-09T18:10:00+08:00` as `2026-10-09 18:10`.
 * Returns the em-dash for missing timestamps — an unknown time is never "刚刚".
 */
export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return EM_DASH;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return EM_DASH;
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(
    d.getMinutes(),
  )}`;
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return EM_DASH;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return EM_DASH;
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

/** Relative age in Chinese, used for "数据截至" phrasing. */
export function relativeFrom(iso: string | null | undefined, now = new Date()): string {
  if (!iso) return "时间未知";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "时间未知";
  const minutes = Math.round((now.getTime() - d.getTime()) / 60000);
  if (minutes < 1) return "刚刚";
  if (minutes < 60) return `${minutes} 分钟前`;
  const hours = Math.round(minutes / 60);
  if (hours < 48) return `${hours} 小时前`;
  const days = Math.round(hours / 24);
  return `${days} 天前`;
}

/** "未知" is first-class. Use it whenever a value simply is not knowable yet. */
export const UNKNOWN = "未知";
