/**
 * Research-lab data access.
 *
 * The research snapshot is a separate read-only endpoint from the ledger snapshot: it
 * comes from `$APP_DATA_DIR/research/` and never mixes with holdings, cash or the
 * official daily close. Under `file://` (design prototype) there is no bridge, and this
 * module says so instead of serving demo research results.
 */

import { BridgeError, resolveBridge } from "./httpClient";

export interface MarketMetrics {
  close: number | null;
  ma20: number | null;
  ma60: number | null;
  ma20_slope_5d: number | null;
  ret20: number | null;
  ret60: number | null;
  vol20_annual: number | null;
  vol_percentile_1y: number | null;
  vol_level: string;
  amount_ratio_5_20: number | null;
  volume_level: string;
  breadth_ma20: number | null;
  breadth_ma60: number | null;
  breadth_sample: number;
  indices: Record<string, { name: string; ret20: number | null; last: number }>;
  sectors: {
    symbol: string;
    name: string;
    ret5: number | null;
    ret20: number;
    rank: number;
    relative: string;
    above_ma20: boolean;
  }[];
  sectors_weak: MarketMetrics["sectors"];
}

export interface MarketState {
  available: boolean;
  reason?: string;
  as_of?: string;
  label?: string;
  label_text?: string;
  trend_score?: number;
  data_dates?: { start: string; end: string; bars: number };
  metrics?: MarketMetrics;
  evidence?: { rule: string; observed: string; verdict: string }[];
  history?: { date: string; label: string; label_text: string; close: number; trend_score: number; vol_annual: number | null }[];
  history_note?: string;
  rules?: string[];
  universe?: { as_of: string | null; size: number; coverage_note: string | null };
  source?: string;
  computed_at?: string;
}

export interface CurvePoint {
  date: string;
  equity: number;
  benchmark?: number;
  equal_weight?: number;
  cash?: number;
}

export interface ExperimentMetrics {
  start?: string;
  end?: string;
  trading_days?: number;
  final_equity?: number;
  total_return?: number | null;
  cagr?: number | null;
  annual_vol?: number | null;
  sharpe?: number | null;
  max_drawdown?: number | null;
  max_drawdown_peak?: string | null;
  max_drawdown_trough?: string | null;
  trade_count?: number;
  turnover_annual?: number | null;
  win_rate?: number | null;
  total_fees?: number;
  benchmark_total_return?: number | null;
  excess_total_return?: number | null;
  equal_weight_total_return?: number | null;
  excess_vs_equal_weight?: number | null;
  blocked_fills?: number;
}

export interface Experiment {
  id: string;
  strategy: string;
  label: string;
  description?: string;
  params: { lookback: number; rebalance_days: number; top_k: number };
  status: string;
  metrics: ExperimentMetrics;
  regime_performance?: Record<string, { label: string; days: number; avg_daily: number | null; cumulative: number }>;
  equity_curve: CurvePoint[];
  assumptions?: string[];
  reason?: string | null;
  dataset?: { id: string; start: string; end: string; symbols: number; source: string; note?: string };
  reproduce?: string;
  trade_count_total?: number;
}

export interface ComparisonRow {
  id: string;
  strategy: string;
  label: string;
  lookback: number;
  rebalance: number;
  status: string;
  total_return: number | null;
  benchmark_return: number | null;
  excess_return: number | null;
  max_drawdown: number | null;
  sharpe: number | null;
  turnover: number | null;
  trade_count: number | null;
}

export interface Candidate {
  symbol: string;
  name: string;
  rank: number;
  score: number;
  price: number;
  date: string;
  data_as_of: string;
  mom20: number;
  ret5: number | null;
  vol20: number;
  ma20_gap: number | null;
  drawdown60: number | null;
  amount_ratio: number | null;
  amount_5d: number;
  factors: { key: string; label: string; value: number | null; percentile?: number; direction?: string }[];
  window: string;
  tradable: { status: string; note: string };
  thesis: string;
  risk: string;
  invalidation: string;
  catalyst: string | null;
  catalyst_note: string;
  research_link: string;
  suspended: boolean;
}

export interface CandidateBoard {
  available: boolean;
  reason?: string;
  as_of?: string;
  candidates: Candidate[];
  coverage?: {
    universe_size: number;
    eligible: number;
    excluded: number;
    excluded_sample: { symbol: string; reason: string }[];
    coverage_note: string;
    method: string;
  };
  source?: string;
  risk_note?: string;
}

export interface ValueCandidate {
  symbol: string; name: string; rank: number; score: number;
  price: number; data_as_of: string; quote_time: string; source: string;
  pb: number | null; pe_ttm: number | null; total_cap: number | null;
  turnover: number | null; amount: number | null; industry: string;
  parent_profit: number | null; operating_cashflow: number | null;
  prior_parent_profit: number | null; financial_period: string | null;
  prior_period: string | null; profit_notice: string | null; cashflow_notice: string | null;
  quality: string; signals: string[]; thesis: string; risk: string; invalidation: string;
  tradable: { status: string; note: string }; rule_version: string; is_demo: boolean;
  priority_reason?: string;
  priority_evidence?: { cash_coverage: number; valuation_distance: number; earnings_growth?: number | null };
  /** 任务书 §1 的三类研究方向：A 折价 / C 合理估值成长 / B 周期下行待确认；
   *  M 模型不适用、X 价值陷阱、G 增速异常——后三类只展示，不进优先名单。 */
  candidate_class?: "A" | "B" | "C" | "M" | "X" | "G" | null;
  status?: "WATCH_EARLY" | "NEEDS_CONFIRMATION" | "VALUE_TRAP_RISK" | "INSUFFICIENT_EVIDENCE" | "RUN_UP_REASSESS" | "NO_BUY";
  earnings_growth?: number | null;
  cash_coverage?: number | null;
  yoy_period?: string | null;
  /** First-seen evidence carried across reruns; never regenerated after the fact. */
  first_seen_day?: string | null;
  first_seen_price?: number | null;
  first_seen_rule_version?: string | null;
  seen_runs?: number;
  appearance?: "new" | "retained";
}

export interface RadarRun {
  run_id?: string;
  trigger?: "auto" | "catchup" | "manual" | "page";
  planned_at?: string | null;
  started_at?: string | null;
  finished_at?: string | null;
  status?: "RUNNING" | "SUCCESS" | "FAILED" | "BUSY";
  data_day?: string | null;
  rule_version?: string | null;
  idempotency_key?: string | null;
  candidate_count?: number;
  duplicate?: boolean;
  no_new_data?: boolean | null;
  error?: string | null;
  elapsed_seconds?: number;
}

export interface RadarStatus {
  schedule: {
    timezone: string; hour: number; minute: number;
    next_planned_at: string; last_due_plan: string;
    pending_catchup: boolean; auto_enabled: boolean;
    in_process: boolean; thread_running: boolean;
    last_tick_at: string | null; note: string;
  };
  last_auto: RadarRun | null;
  last_manual: RadarRun | null;
  runs: RadarRun[];
  snapshot: { as_of?: string | null; computed_at?: string | null; rule_version?: string; candidates?: number; saved_at?: string | null } | null;
}

export interface ValueBoard {
  status: "BUILDING" | "READY" | "FAILED";
  available: boolean; reason?: string; as_of?: string; computed_at?: string;
  rule_version?: string; risk_note?: string; candidates: ValueCandidate[];
  /** Diff against the previous saved list: new / retained / removed with reasons. */
  history?: {
    previous_as_of?: string | null;
    previous_computed_at?: string | null;
    new: string[];
    retained: string[];
    removed: { symbol: string; name?: string | null; last_seen_day?: string | null; last_rank?: number | null; reason: string }[];
    note: string;
  };
  run?: RadarRun;
  saved_at?: string;
  coverage?: {
    market_total: number | null; source_records: number; universe_size: number; listed: number;
    tradable: number; financial_covered: number; valuation_covered: number;
    eligible: number; no_signal: number; excluded: number; master_as_of: string | null;
    excluded_reasons: Record<string, number>; excluded_sample: { symbol: string; reason: string }[];
    method: string; coverage_note: string; source_errors: string[];
    priority_eligible: number; priority_rejected: number; displayed: number; deferred: number;
    priority_limit: number; priority_method: string;
    priority_rejected_reasons: Record<string, number>; priority_missing_fields: Record<string, number>;
    class_counts?: Record<string, number>;
    class_displayed?: Record<string, number>;
  };
}

export async function fetchValueBoard(refresh = false, signal?: AbortSignal): Promise<ValueBoard> {
  const { mode, config } = resolveBridge();
  if (mode !== "live_backend" || !config) throw new BridgeError("机会筛选需要桌面本地服务；当前未连接真实数据");
  const response = await fetch(`${config.baseUrl}/api/research/opportunities?refresh=${refresh}`, {
    headers: { "x-investment-os-token": config.token }, signal,
  });
  if (!response.ok) throw new BridgeError(`机会筛选读取失败（HTTP ${response.status}）`, response.status);
  const board = await response.json() as ValueBoard;
  if (board.status === "READY" && (board.coverage?.priority_limit !== 10 ||
    board.candidates.length > 10 || board.candidates.some(row => !row.priority_reason))) {
    throw new BridgeError("筛选服务尚未提供新版质量核对结果，请退出并重新打开新版桌面软件后重试");
  }
  return board;
}

/** Schedule + run history. Read-only and side-effect free: the page must be able to
 *  explain "自动跑没跑、补没补、失败没有" without triggering another scan. */
export async function fetchRadarStatus(signal?: AbortSignal): Promise<RadarStatus> {
  const { mode, config } = resolveBridge();
  if (mode !== "live_backend" || !config) throw new BridgeError("扫描状态需要桌面本地服务；当前未连接真实数据");
  const response = await fetch(`${config.baseUrl}/api/research/radar/status`, {
    headers: { "x-investment-os-token": config.token }, signal,
  });
  if (!response.ok) throw new BridgeError(`扫描状态读取失败（HTTP ${response.status}）`, response.status);
  return await response.json() as RadarStatus;
}

export interface ResearchBoard {
  status: "READY" | "NOT_READY" | "EMPTY";
  built_at?: string;
  stale?: boolean;
  age_hours?: number;
  dataset?: {
    id: string;
    start: string;
    end: string;
    symbols: number;
    rows: number;
    source: string;
    note: string;
    excluded: number;
    universe?: { coverage_note?: string; rule?: string; selected?: number };
  };
  market?: MarketState;
  experiments?: Experiment[];
  comparison?: ComparisonRow[];
  candidates?: CandidateBoard;
  bias_note?: string;
  source_note?: string;
  build?: { running: boolean; step?: string; error?: string | null; started_at?: string };
  message?: string;
}

export async function fetchResearchBoard(): Promise<ResearchBoard> {
  const { mode, config } = resolveBridge();
  if (mode !== "live_backend" || !config) {
    throw new BridgeError("研究数据需要桌面版本地服务；当前是静态预览");
  }
  const response = await fetch(`${config.baseUrl}/api/research/board`, {
    headers: { "x-investment-os-token": config.token },
  });
  if (!response.ok) {
    throw new BridgeError(`研究数据读取失败（HTTP ${response.status}）`, response.status);
  }
  return (await response.json()) as ResearchBoard;
}

export function isResearchReady(board: ResearchBoard | null): boolean {
  return !!board && board.status === "READY";
}
