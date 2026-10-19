/**
 * Domain contract for the Investment OS v3 front end.
 *
 * Field naming follows PRD §8 (API & background state contract). Every object that
 * carries a number the user might act on also carries provenance:
 *   status / source / as_of / checked_at / is_demo
 * `null` is always allowed and must render as an explicit "unknown", never as 0.
 */

export type Reliability = "verified" | "unverified" | "stale" | "unavailable" | "failed";

/** How a value came to exist. Drives the wording of every provenance chip. */
export type ProvenanceKind =
  | "broker_authorized_readonly"
  | "broker_export_file"
  | "user_snapshot_screenshot"
  | "public_market_data"
  | "public_disclosure"
  | "computed_rule"
  | "ai_draft"
  | "design_fixture";

export interface Provenance {
  kind: ProvenanceKind;
  /** Human label. Must be readable by a non-technical owner. */
  label: string;
  source_ref: string | null;
  as_of: string | null;
  checked_at: string | null;
  is_demo: boolean;
}

export type JobState = "success" | "partial" | "failed" | "idle" | "running" | "paused" | "not_configured";

/**
 * A venue for a single job. `null` counters mean "not measured", which is different
 * from measured-zero. Counting rules live in the fixture adapter, mirroring PRD §5.2.
 */
export interface JobStatus {
  job_name: string;
  label: string;
  state: JobState;
  last_success_at: string | null;
  next_run_at: string | null;
  /** Per-symbol instrument counts — NOT database write counts. */
  counters: {
    requested: number;
    validated: number;
    changed: number;
    unchanged: number;
    failed: number;
    outdated: number;
    demo_excluded: number;
  };
  detail: string | null;
  /** Raw technical fields are only ever rendered inside the diagnostics view. */
  diagnostics: { provider: string; http_status: number | null; retry_count: number; raw: string } | null;
}

export interface HealthSummary {
  checked_at: string;
  trading_day: string;
  /** Coverage of holdings + watchlist by a合格 quote. */
  quote_coverage: { covered: number; expected: number };
  disclosure_coverage: { covered: number; expected: number };
  account_coverage: { connected: number; known: number };
  jobs: JobStatus[];
  is_demo: boolean;
}

export interface Account {
  id: string;
  name: string;
  account_type: "brokerage" | "bank" | "cash";
  currency: string;
  /** null = not reconciled. Never render a fabricated balance. */
  verified_total: number | null;
  verified_cash: number | null;
  /** Which of the three asset tiers this account sits in. */
  tier: "screenshot_snapshot" | "verified_current" | "complete_portfolio";
  completeness: "partial" | "complete" | "unknown";
  sync_capability: "readonly_api" | "export_file" | "snapshot_only" | "none";
  provenance: Provenance;
}

export interface Holding {
  id: string;
  symbol: string;
  name: string;
  market: "CN" | "HK" | "US";
  asset_type: "stock" | "etf";
  account_id: string;
  quantity: number;
  /** Cost derived from a screenshot (market value − floating P&L) is flagged, not hidden. */
  average_cost: number | null;
  cost_is_derived: boolean;
  /** Latest *eligible* price only. Demo/offline prices are excluded upstream. */
  mark_price: number | null;
  mark_price_date: string | null;
  market_value: number | null;
  unrealized_pnl: number | null;
  realized_pnl: number | null;
  research_state: ResearchState;
  quote_provenance: Provenance;
  cost_provenance: Provenance;
  stale: boolean;
  /** Company actions (splits, ETF share changes) the ledger cannot yet explain. */
  needs_reconciliation: boolean;
}

export type ResearchState =
  | "undiscovered"
  | "screening"
  | "deep_research"
  | "tracking"
  | "paused"
  | "thesis_broken";

export interface WatchItem {
  symbol: string;
  name: string;
  market: string;
  asset_type: "stock" | "etf";
  source: "broker_export" | "platform_api" | "local_watchlist";
  research_state: ResearchState;
  last_sync: string | null;
  thesis_id: string | null;
  theme: string | null;
}

export type EventSeverity = "critical" | "high" | "medium" | "low";
export type EventReviewState = "unread" | "reviewed" | "deferred";

/** Structured event-inference payload, mirroring PRD §6.3. */
export interface EventInference {
  facts: { statement: string; source_url: string; as_of: string }[];
  estimated_impacts: { mechanism: string; assumptions: string[] }[];
  unknowns: string[];
  thesis_change: { prior_version: string; changed_variable: string; assessment: string } | null;
  counterarguments: string[];
  followup_checks: string[];
  status: "draft_needs_review" | "reviewed" | "rejected";
}

export interface MarketEvent {
  id: string;
  symbol: string;
  event_type: string;
  title: string;
  /** One sentence of fact. Without an original source this may not be presented as fact. */
  fact: string;
  severity: EventSeverity;
  published_at: string | null;
  collected_at: string;
  review_state: EventReviewState;
  /** The research hypothesis this event touches, if any. */
  thesis_symbol: string | null;
  thesis_impact: string | null;
  open_questions: string[];
  /** 100%-required for "verified fact" admission (PRD §1.2). */
  evidence: { url: string | null; title: string; source_name: string; published_at: string | null }[];
  /** Set when this row is a correction/supplement of an earlier event. */
  revision_of: string | null;
  inference: EventInference | null;
  is_demo: boolean;
}

export interface ThesisVersion {
  version: number;
  author: "user" | "ai_draft";
  created_at: string;
  note: string;
  review_status: "draft" | "pending_review" | "approved";
  rule_or_model_version: string;
}

export interface ResearchDossier {
  symbol: string;
  name: string;
  market: string;
  asset_type: "stock" | "etf";
  research_state: ResearchState;
  one_line_thesis: string | null;
  /** Distinguishes the user's own words from an AI rewrite (PRD §4.3). */
  one_line_thesis_author: "user" | "ai_draft" | null;
  last_analysis_at: string | null;
  verified_facts: { label: string; value: string; source: string; report_period: string; fetched_at: string }[];
  open_questions: string[];
  counterarguments: string[];
  valuation: {
    method: string | null;
    bear: { value: string; assumptions: string[] } | null;
    base: { value: string; assumptions: string[] } | null;
    bull: { value: string; assumptions: string[] } | null;
    computable: boolean;
    blocked_reason: string | null;
  };
  etf_template: {
    tracked_index: string;
    top10_weight: string;
    premium_discount: string;
    liquidity: string;
    management_fee: string;
    overlap_note: string;
  } | null;
  versions: ThesisVersion[];
  events: MarketEvent[];
}

export interface OpportunityCandidate {
  symbol: string;
  name: string;
  sector_group: "non_financial" | "bank" | "broker" | "insurer" | "etf";
  direction: string;
  screen_metrics: { label: string; value: string; computable: boolean }[];
  inclusion_reason: string;
  exclusion_or_hold_reason: string;
  missing_evidence: string[];
  distance_to_condition: string;
  data_coverage: "missing" | "partial" | "sufficient";
  stage: "screened" | "deep_research" | "tracking";
  risk_flags: string[];
}

export interface DecisionRecord {
  id: string;
  symbol: string;
  decision_at: string;
  decision_type: "buy" | "sell" | "no_buy" | "watch" | "thesis_change";
  info_as_of: string;
  original_view: string;
  key_assumptions: string[];
  strongest_counterargument: string;
  valuation_scenario: string;
  expected_verification_points: string[];
  evidence_links: string[];
  outcome: string | null;
  outcome_recorded_at: string | null;
  versions: { at: string; by: string; what: string; why: string }[];
  is_demo: boolean;
}

export interface NotificationItem {
  id: string;
  level: 1 | 2 | 3;
  title: string;
  detail: string;
  symbol: string | null;
  created_at: string;
  review_state: EventReviewState;
  source_url: string | null;
}

/** Whole-app payload. One object per review "scenario" so every state is reachable. */
export interface AppData {
  scenario: ScenarioKey;
  health: HealthSummary;
  today_brief: {
    headline: string;
    check_scope: string;
    priority_items: MarketEvent[];
    portfolio_summary: {
      verified_market_value: number | null;
      account_coverage_ratio: number | null;
      quote_coverage_ratio: number | null;
      /** Largest single-position weight over the *verified* security value, or null if not computable. */
      concentration_weight: number | null;
      concentration_note: string;
      caveat: string;
    };
  };
  accounts: Account[];
  holdings: Holding[];
  watchlist: WatchItem[];
  events: MarketEvent[];
  research: Record<string, ResearchDossier>;
  opportunities: OpportunityCandidate[];
  decisions: DecisionRecord[];
  notifications: NotificationItem[];
  review_due: { symbol: string; name: string; due_at: string; reason: string }[];
}

export type ScenarioKey =
  | "healthy"
  | "event_found"
  | "duplicate_event"
  | "source_outage"
  | "screenshot_only";

/* ------------------------------------------------------------------ 盘中行情
 * Display-only reference prices. They never enter `AppData.holdings.mark_price`,
 * `market_value` or any formal valuation; the UI labels them as such.
 */

export type QuoteMarketState = "pre_open" | "auction" | "trading" | "lunch" | "closed" | "weekend";

export interface IntradayQuote {
  symbol: string;
  code: string;
  name: string;
  asset_type: "stock" | "etf" | "index";
  price: number | null;
  previous_close: number | null;
  change: number | null;
  /** Fraction, e.g. 0.0063 = +0.63%. */
  change_pct: number | null;
  open: number | null;
  high: number | null;
  low: number | null;
  volume: number | null;
  /** Turnover in CNY when the provider supplies it. */
  amount: number | null;
  quote_time: string | null;
  fetched_at: string;
  source: string;
  source_url: string | null;
  is_stale: boolean;
  stale_reason: string | null;
}

export interface QuoteBoardError {
  symbol?: string;
  provider?: string;
  reason: string;
}

export interface QuoteBoard {
  fetched_at: string;
  market_state: QuoteMarketState;
  market_state_label: string;
  is_trading_day: boolean;
  poll_after_seconds: number;
  quotes: IntradayQuote[];
  errors: QuoteBoardError[];
  providers: string[];
  stale_count: number;
  served_from_cache: boolean;
  cache_age_seconds: number;
  is_demo: boolean;
  notice: string;
  warning?: string;
}
