/**
 * Demo fixture adapter — the ONLY data source for the prototype.
 *
 * Rules enforced here (PRD §5.2, 04_页面状态与数据样例 §7):
 *   1. Every object carries `is_demo: true` and a `design_fixture` provenance kind.
 *   2. One-off values come from the existing ledger snapshot (quantities, cash) so the
 *      UI is consistent with the real book, but prices/events here are DEMO values and
 *      are labelled as such on screen.
 *   3. No event is written as if it really happened. The event scenario is explicitly a
 *      "回放素材" (replay fixture).
 *   4. `null` is used wherever a real system could not know the answer yet.
 *
 * Swapping this file for a live FastAPI client later must not require page changes —
 * that is why all pages read through `src/api/client.ts`.
 */

import type {
  Account,
  AppData,
  DecisionRecord,
  Holding,
  MarketEvent,
  NotificationItem,
  OpportunityCandidate,
  ResearchDossier,
  ScenarioKey,
  WatchItem,
} from "../types";

const NOW = "2026-10-09T18:10:00+08:00";
const TRADING_DAY = "2026-10-09";

/**
 * Evidence links must actually open something (05 §RESEARCH-10: "离线回放可使用可信录制
 * 文件，不得生成无效伪网址"). Demo events therefore point at a recorded-source page that
 * ships with the build, instead of a fake `*.invalid` hostname that dead-ends the user.
 */
const EVIDENCE_REPLAY = "./evidence/demo-000538-q3.html";

const demoProv = (label: string, asOf: string | null = NOW) => ({
  kind: "design_fixture" as const,
  label,
  source_ref: null,
  as_of: asOf,
  checked_at: NOW,
  is_demo: true,
});

/* ------------------------------------------------------------------ accounts */

const ACCOUNT_CONNECTED: Account = {
  id: "acc-screenshot",
  name: "证券账户（截图）",
  account_type: "brokerage",
  currency: "CNY",
  verified_total: 40561.1,
  verified_cash: 359.7,
  tier: "verified_current",
  completeness: "partial",
  sync_capability: "export_file",
  provenance: demoProv("设计演示：模拟已通过券商导出文件核对"),
};

const ACCOUNT_SNAPSHOT_ONLY: Account = {
  ...ACCOUNT_CONNECTED,
  verified_total: null,
  verified_cash: null,
  tier: "screenshot_snapshot",
  completeness: "unknown",
  sync_capability: "snapshot_only",
  provenance: demoProv("设计演示：仅历史截图，未与券商核对", "2026-10-09T00:00:00+08:00"),
};

/* ------------------------------------------------------------------ holdings */

function holding(
  partial: Omit<Holding, "quote_provenance" | "cost_provenance">,
  priceAsOf: string | null,
  priceLabel: string,
): Holding {
  return {
    ...partial,
    quote_provenance: demoProv(priceLabel, priceAsOf),
    cost_provenance: {
      kind: "user_snapshot_screenshot",
      label: "截图市值 − 截图浮动盈亏 推导（非券商流水）",
      source_ref: null,
      as_of: "2026-10-09T00:00:00+08:00",
      checked_at: NOW,
      is_demo: true,
    },
  };
}

const HOLDINGS_VERIFIED: Holding[] = [
  holding(
    {
      id: "h1",
      symbol: "159567",
      name: "港股创新药ETF银华",
      market: "CN",
      asset_type: "etf",
      account_id: "acc-screenshot",
      quantity: 44400,
      average_cost: 0.7189,
      cost_is_derived: true,
      mark_price: 0.679,
      mark_price_date: TRADING_DAY,
      market_value: 30147.6,
      unrealized_pnl: -1776.47,
      realized_pnl: 0,
      research_state: "tracking",
      stale: false,
      needs_reconciliation: false,
    },
    TRADING_DAY,
    "设计演示：模拟公开日线（收盘）",
  ),
  holding(
    {
      id: "h2",
      symbol: "159516",
      name: "半导体设备ETF国泰",
      market: "CN",
      asset_type: "etf",
      account_id: "acc-screenshot",
      quantity: 7900,
      average_cost: 0.6916,
      cost_is_derived: true,
      mark_price: 0.622,
      mark_price_date: TRADING_DAY,
      market_value: 4913.8,
      unrealized_pnl: -550.1,
      realized_pnl: 0,
      research_state: "tracking",
      stale: false,
      needs_reconciliation: true,
    },
    TRADING_DAY,
    "设计演示：模拟公开日线（收盘）",
  ),
  holding(
    {
      id: "h3",
      symbol: "000538",
      name: "云南白药",
      market: "CN",
      asset_type: "stock",
      account_id: "acc-screenshot",
      quantity: 100,
      average_cost: 51.33,
      cost_is_derived: true,
      mark_price: 51.4,
      mark_price_date: TRADING_DAY,
      market_value: 5140,
      unrealized_pnl: 7,
      realized_pnl: 0,
      research_state: "deep_research",
      stale: false,
      needs_reconciliation: false,
    },
    TRADING_DAY,
    "设计演示：模拟公开日线（收盘）",
  ),
];

const HOLDINGS_STALE: Holding[] = HOLDINGS_VERIFIED.map((h) => ({
  ...h,
  mark_price: null,
  mark_price_date: null,
  market_value: null,
  unrealized_pnl: null,
  stale: true,
  quote_provenance: {
    kind: "design_fixture",
    label: "设计演示：行情源失败，无合格报价",
    source_ref: null,
    as_of: null,
    checked_at: NOW,
    is_demo: true,
  },
}));

const HOLDINGS_SNAPSHOT_ONLY: Holding[] = HOLDINGS_VERIFIED.map((h) => ({
  ...h,
  market_value: h.symbol === "159567" ? 30147.6 : h.symbol === "159516" ? 4913.8 : 5140,
  unrealized_pnl: h.symbol === "159567" ? -1776.47 : h.symbol === "159516" ? -550.1 : 7,
  mark_price: null,
  mark_price_date: null,
  stale: true,
  quote_provenance: {
    kind: "user_snapshot_screenshot",
    label: "设计演示：仅历史截图，无当日合格报价",
    source_ref: null,
    as_of: "2026-10-09T00:00:00+08:00",
    checked_at: NOW,
    is_demo: true,
  },
}));

/* ------------------------------------------------------------------ watchlist */

const WATCHLIST: WatchItem[] = [
  { symbol: "600519", name: "贵州茅台", market: "CN", asset_type: "stock", source: "broker_export", research_state: "deep_research", last_sync: NOW, thesis_id: "600519", theme: "消费" },
  { symbol: "300750", name: "宁德时代", market: "CN", asset_type: "stock", source: "broker_export", research_state: "screening", last_sync: NOW, thesis_id: null, theme: "新能源" },
  { symbol: "600276", name: "恒瑞医药", market: "CN", asset_type: "stock", source: "platform_api", research_state: "screening", last_sync: NOW, thesis_id: null, theme: "创新药" },
  { symbol: "002594", name: "比亚迪", market: "CN", asset_type: "stock", source: "broker_export", research_state: "tracking", last_sync: NOW, thesis_id: null, theme: "汽车" },
  { symbol: "688981", name: "中芯国际", market: "CN", asset_type: "stock", source: "local_watchlist", research_state: "undiscovered", last_sync: null, thesis_id: null, theme: "半导体" },
  { symbol: "601398", name: "工商银行", market: "CN", asset_type: "stock", source: "local_watchlist", research_state: "screening", last_sync: NOW, thesis_id: null, theme: "银行（金融分型）" },
];

/* ------------------------------------------------------------------ events */

const EVENT_REPLAY: MarketEvent = {
  id: "evt-0001",
  symbol: "000538",
  event_type: "定期经营情况（回放素材）",
  title: "【设计演示 · 回放素材】某持仓标的披露季度经营情况，需核对原假设",
  fact:
    "以下为设计评审用的回放素材，不是真实公告：假设该标的本期经营现金流与净利润的匹配度较上一报告期下降，需核对报告期与口径后再判断是否影响原假设。",
  severity: "high",
  published_at: "2026-10-09T16:40:00+08:00",
  collected_at: "2026-10-09T16:41:12+08:00",
  review_state: "unread",
  thesis_symbol: "000538",
  thesis_impact: "若现金流匹配度下降持续，原「盈利质量稳定」假设需要复核；估值锚点可能下移。",
  open_questions: [
    "报告期与去年同期是否同口径？",
    "下降是否来自一次性项目（费用计提、应收减值）？",
    "经营现金流下降与收入变化是否方向一致？",
  ],
  evidence: [
    {
      url: EVIDENCE_REPLAY,
      title: "【设计演示】回放素材：季度经营情况摘要",
      source_name: "设计演示回放（录制素材，非真实来源）",
      published_at: "2026-10-09T16:40:00+08:00",
    },
  ],
  revision_of: null,
  inference: {
    facts: [
      {
        statement: "设计演示：回放素材显示经营现金流与净利润匹配度较上一报告期下降。",
        source_url: EVIDENCE_REPLAY,
        as_of: "2026-10-09",
      },
    ],
    estimated_impacts: [
      {
        mechanism: "若现金流匹配度下降属于经常性，自由现金流假设需要下调，保守情景估值随之下降。",
        assumptions: ["下降不是一次性计提", "后续报告期未恢复"],
      },
    ],
    unknowns: ["报告期口径", "一次性项目占比", "审计意见是否变化"],
    thesis_change: {
      prior_version: "v3（用户原话：盈利质量稳定，关注资产折价）",
      changed_variable: "经营现金流与利润的匹配度",
      assessment: "需要复核，尚不足以推翻原假设",
    },
    counterarguments: [
      "单期现金流波动在制造业与消费品行业中常见，不能据此判定盈利质量恶化。",
      "若同期应收账龄未恶化，则现金流下降可能只是结算节奏差异。",
    ],
    followup_checks: ["拉取近 8 个季度经营现金流/净利润比值", "核对应收账款账龄表", "确认是否存在非经常性损益"],
    status: "draft_needs_review",
  },
  is_demo: true,
};

const EVENT_CORRECTION: MarketEvent = {
  ...EVENT_REPLAY,
  id: "evt-0001-r1",
  event_type: "更正公告（回放素材）",
  title: "【设计演示 · 回放素材】同一事项的更正版本，作为独立版本处理",
  revision_of: "evt-0001",
  review_state: "unread",
  severity: "medium",
  published_at: "2026-10-09T17:20:00+08:00",
  collected_at: "2026-10-09T17:21:03+08:00",
  open_questions: ["更正了哪个数字？", "是否改变了结论方向？"],
};

const EVENT_STALE_PRICE: MarketEvent = {
  id: "evt-0002",
  symbol: "159516",
  event_type: "数据质量（非公告）",
  title: "【设计演示】该标的行情源本轮失败，无法判断是否有新变化",
  fact: "设计演示：行情采集本轮失败，系统没有取到该标的的合格报价；这属于「检查未完成」，不等于「无事发生」。",
  severity: "medium",
  published_at: null,
  collected_at: NOW,
  review_state: "unread",
  thesis_symbol: "159516",
  thesis_impact: "无法评估。缺少有效报价时不得给出「维持判断」的结论。",
  open_questions: ["上游是否恢复？", "是否有未读公告？"],
  evidence: [],
  revision_of: null,
  inference: null,
  is_demo: true,
};

const EVENT_ARCHIVE: MarketEvent = {
  id: "evt-0003",
  symbol: "688981",
  event_type: "研究提醒（留档）",
  title: "【设计演示】该标的尚未建立研究假设，等待首轮筛选证据",
  fact: "设计演示：自选池中的标的只有行情与基础信息，没有研究卡，因此系统只做留档提醒，不生成结论。",
  severity: "low",
  published_at: null,
  collected_at: "2026-10-09T17:55:00+08:00",
  review_state: "unread",
  thesis_symbol: null,
  thesis_impact: null,
  open_questions: ["是否要为其建立研究假设？", "证据是否达到初筛标准？"],
  evidence: [],
  revision_of: null,
  inference: null,
  is_demo: true,
};

/* ------------------------------------------------------------------ research */

const DOSSIER_000538: ResearchDossier = {
  symbol: "000538",
  name: "云南白药",
  market: "CN",
  asset_type: "stock",
  research_state: "deep_research",
  one_line_thesis: "研究经营现金流、资产质量与估值安全边际是否匹配；不预设买入结论，保留证据检验过程。",
  one_line_thesis_author: "user",
  last_analysis_at: null,
  verified_facts: [
    { label: "财务数据", value: "尚未连接最新正式财报 —— 不显示伪造值", source: "待接入", report_period: "—", fetched_at: "—" },
    { label: "持仓关系", value: "历史截图包含该证券，需与券商资产再次核对", source: "用户历史截图 2026-10-09", report_period: "—", fetched_at: NOW },
    { label: "公告", value: "待接入官方公告时间线；当前仅有 1 条设计演示回放素材", source: "设计演示回放", report_period: "—", fetched_at: NOW },
  ],
  open_questions: [
    "盈利质量：利润与经营现金流是否长期匹配？",
    "资产质量：是否存在重要减值或非经营资产问题？",
    "价值安全边际：保守估值下是否仍有折价？",
  ],
  counterarguments: [
    "如果利润质量持续恶化，低 PE 可能是价值陷阱。",
    "如果业务竞争格局变化，历史估值锚点可能失效。",
    "如果财务数据不充分，应暂停生成精确目标价。",
  ],
  valuation: {
    method: null,
    bear: null,
    base: null,
    bull: null,
    computable: false,
    blocked_reason: "缺少可核对的正式财报（报告期、口径、来源），不能生成三情景估值。",
  },
  etf_template: null,
  versions: [
    {
      version: 3,
      author: "user",
      created_at: "2026-10-09T15:02:00+08:00",
      note: "用户修订：强调资产质量与现金流匹配，弱化短期利润弹性。",
      review_status: "approved",
      rule_or_model_version: "user-edit",
    },
    {
      version: 2,
      author: "ai_draft",
      created_at: "2026-10-09T14:40:00+08:00",
      note: "AI 草稿：补充反证清单（现金真实性、受限资产、有息负债）。",
      review_status: "pending_review",
      rule_or_model_version: "model=未配置（模拟）· prompt=v1",
    },
    {
      version: 1,
      author: "user",
      created_at: "2026-10-09T14:10:00+08:00",
      note: "建仓理由初稿。",
      review_status: "approved",
      rule_or_model_version: "user-edit",
    },
  ],
  events: [EVENT_REPLAY],
};

const DOSSIER_159567: ResearchDossier = {
  symbol: "159567",
  name: "港股创新药ETF银华",
  market: "CN",
  asset_type: "etf",
  research_state: "tracking",
  one_line_thesis: "跟踪创新药指数长期回报，关注成分变化与溢价水平，不按公司资产折价框架评估。",
  one_line_thesis_author: "user",
  last_analysis_at: null,
  verified_facts: [
    { label: "持仓关系", value: "44,400 份（截图口径），需与券商份额核对", source: "用户历史截图 2026-10-09", report_period: "—", fetched_at: NOW },
    { label: "成分与指数", value: "待接入指数公司与基金公告", source: "待接入", report_period: "—", fetched_at: "—" },
  ],
  open_questions: ["前十大成分占比是否变化？", "当前是溢价还是折价？", "与现有 A 股医药持仓重叠多少？"],
  counterarguments: [
    "跨境 ETF 存在汇率与额度因素，溢价买入会放大回撤。",
    "创新药行业的政策与研发失败风险无法通过低估值对冲。",
  ],
  valuation: {
    method: "ETF 不使用公司资产折价模型",
    bear: null,
    base: null,
    bull: null,
    computable: false,
    blocked_reason: "ETF 采用指数风险暴露、溢折价与流动性模板，不计算净现金/ PB 三情景。",
  },
  etf_template: {
    tracked_index: "待接入（指数公司公告）",
    top10_weight: "待接入",
    premium_discount: "待接入（需 IOPV 或盘口数据）",
    liquidity: "待接入（成交额与买卖价差）",
    management_fee: "待接入（基金合同）",
    overlap_note: "待与 000538 等现有医药持仓做重叠度分析",
  },
  versions: [
    {
      version: 2,
      author: "user",
      created_at: "2026-10-09T15:30:00+08:00",
      note: "补充跨境溢价与汇率风险的关注点。",
      review_status: "approved",
      rule_or_model_version: "user-edit",
    },
  ],
  events: [EVENT_STALE_PRICE],
};

/* ------------------------------------------------------------------ opportunities */

const OPPORTUNITIES: OpportunityCandidate[] = [
  {
    symbol: "000541",
    name: "佛山照明",
    sector_group: "non_financial",
    direction: "资产折价",
    screen_metrics: [
      { label: "PB", value: "待核验（缺报告期）", computable: false },
      { label: "净现金", value: "待核验", computable: false },
      { label: "经营现金流", value: "待核验", computable: false },
    ],
    inclusion_reason: "历史 PB 处于低位区间，曾被列为资产折价观察对象。",
    exclusion_or_hold_reason: "缺少最近报告期数据，无法确认折价是否来自盈利恶化。",
    missing_evidence: ["最近三年年报与最新季报", "现金流量表", "应收账款账龄"],
    distance_to_condition: "距离「低 PB + 现金流未恶化」条件：缺 2 项可验证数据",
    data_coverage: "missing",
    stage: "screened",
    risk_flags: ["盈利与资产减值未排除"],
  },
  {
    symbol: "600519",
    name: "贵州茅台",
    sector_group: "non_financial",
    direction: "盈利与周期",
    screen_metrics: [
      { label: "正常化利润", value: "待核算", computable: false },
      { label: "需求周期位置", value: "定性未完成", computable: false },
    ],
    inclusion_reason: "研究优先级高：盈利能力与需求周期的匹配度决定估值锚点。",
    exclusion_or_hold_reason: "不是烟蒂型标的，进入深研而非折价筛选。",
    missing_evidence: ["渠道库存与批价数据", "最新报告期财报"],
    distance_to_condition: "距离「保守情景下仍有安全边际」：需要三情景估值输入",
    data_coverage: "partial",
    stage: "deep_research",
    risk_flags: ["需求周期与估值同时下移的可能"],
  },
  {
    symbol: "000858",
    name: "五粮液",
    sector_group: "non_financial",
    direction: "保守盈利估值",
    screen_metrics: [
      { label: "价格区间", value: "待更新", computable: false },
      { label: "渠道库存", value: "待核验", computable: false },
    ],
    inclusion_reason: "与已有研究对象形成同业对照。",
    exclusion_or_hold_reason: "先把口径和报告期补齐，再讨论区间。",
    missing_evidence: ["最新报告期财报", "渠道与批价跟踪"],
    distance_to_condition: "数据覆盖不足，暂不设置距离",
    data_coverage: "missing",
    stage: "tracking",
    risk_flags: ["渠道库存与现金流未核验"],
  },
  {
    symbol: "601398",
    name: "工商银行",
    sector_group: "bank",
    direction: "—（金融分型，需单独研究模块）",
    screen_metrics: [
      { label: "适用模型", value: "银行不适用非金融资产折价模型", computable: true },
      { label: "低 PB 说明", value: "低 PB 来自高杠杆经营属性，不能独立触发结论", computable: true },
    ],
    inclusion_reason: "用于演示：金融企业必须与非金融企业分开处理。",
    exclusion_or_hold_reason: "默认排除在烟蒂策略基础筛选之外；如需研究需单独开启金融分型模块。",
    missing_evidence: ["不良率与拨备覆盖率", "净息差", "资本充足率"],
    distance_to_condition: "不参与非金融筛选条件的距离计算",
    data_coverage: "partial",
    stage: "screened",
    risk_flags: ["不能沿用普通资产折价规则", "需评估资产质量与拨备真实性"],
  },
];

/* ------------------------------------------------------------------ decisions */

const DECISIONS: DecisionRecord[] = [
  {
    id: "dec-0001",
    symbol: "000538",
    decision_at: "2026-10-09T15:05:00+08:00",
    decision_type: "watch",
    info_as_of: "2026-10-09",
    original_view: "在补齐正式财报与现金流序列之前，维持观察，不新增仓位。",
    key_assumptions: ["盈利质量稳定", "资产折价仍存在", "无重大治理问题"],
    strongest_counterargument: "若现金流匹配度持续下降，低估值可能是价值陷阱；观察不等于安全。",
    valuation_scenario: "保守/基准/乐观 —— 均未计算（缺正式财报）",
    expected_verification_points: ["下一报告期经营现金流/净利润比值", "应收账款账龄", "审计意见"],
    evidence_links: [],
    outcome: null,
    outcome_recorded_at: null,
    versions: [
      { at: "2026-10-09T15:05:00+08:00", by: "用户", what: "创建决策记录", why: "需要一个可核查的观察期起点" },
      { at: "2026-10-09T16:45:00+08:00", by: "系统（规则）", what: "关联到 1 条设计演示回放事件", why: "该事件涉及同一条关键假设" },
    ],
    is_demo: true,
  },
  {
    id: "dec-0002",
    symbol: "159567",
    decision_at: "2026-10-09T15:20:00+08:00",
    decision_type: "no_buy",
    info_as_of: "2026-10-09",
    original_view: "跨境 ETF 当前不满足「折价且重叠度可控」条件，本轮不买入。",
    key_assumptions: ["创新药指数长期回报可接受", "溢价风险可控"],
    strongest_counterargument: "若长期看好行业，等待折价可能错失趋势；机会成本是真实成本。",
    valuation_scenario: "不适用（ETF）",
    expected_verification_points: ["与现有医药持仓的重叠度", "溢价率回归常态"],
    evidence_links: [],
    outcome: "设计演示：该标的后续上涨，但复盘围绕当时证据质量评价，不直接归类为「投资失败」。",
    outcome_recorded_at: "2026-10-09T17:50:00+08:00",
    versions: [{ at: "2026-10-09T15:20:00+08:00", by: "用户", what: "记录不买入及其理由", why: "保留决策前的判断依据" }],
    is_demo: true,
  },
  {
    id: "dec-0003",
    symbol: "159516",
    decision_at: "2026-10-09T15:40:00+08:00",
    decision_type: "thesis_change",
    info_as_of: "2026-10-09",
    original_view: "半导体设备景气度假设需要下调。",
    key_assumptions: ["资本开支周期", "国产替代速率"],
    strongest_counterargument: "资本开支是长周期变量，单季度数据不足以改变多年假设。",
    valuation_scenario: "未计算",
    expected_verification_points: ["下游资本开支指引"],
    evidence_links: [],
    outcome: null,
    outcome_recorded_at: null,
    versions: [
      { at: "2026-10-09T15:40:00+08:00", by: "用户", what: "提出假设调整", why: "关注到景气度信号转弱" },
      { at: "2026-10-09T16:10:00+08:00", by: "AI 草稿（未采纳）", what: "建议直接下调目标区间", why: "被用户否决：证据不足，不覆盖用户观点" },
      { at: "2026-10-09T16:12:00+08:00", by: "用户", what: "驳回 AI 草稿并保留原判断", why: "缺少可核对的下游资本开支数据" },
    ],
    is_demo: true,
  },
];

/* ------------------------------------------------------------------ notifications */

const NOTIFICATIONS_BASE: NotificationItem[] = [
  {
    id: "ntf-1",
    level: 1,
    title: "关键假设需要复核：000538 现金流匹配度",
    detail: "设计演示回放素材触发了同一条关键假设，需要人工判断是否调整研究结论。",
    symbol: "000538",
    created_at: "2026-10-09T16:41:12+08:00",
    review_state: "unread",
    source_url: EVIDENCE_REPLAY,
  },
  {
    id: "ntf-2",
    level: 2,
    title: "每日摘要：8 支标的已完成日线检查",
    detail: "设计演示：覆盖 8/8，未变化 6，变化 2。没有触发 AI 分析（无新增决策价值的事件）。",
    symbol: null,
    created_at: "2026-10-09T18:05:00+08:00",
    review_state: "unread",
    source_url: null,
  },
  {
    id: "ntf-3",
    level: 3,
    title: "留档：连接与设置中的行情源信息已更新",
    detail: "设计演示：仅留档，不弹窗。",
    symbol: null,
    created_at: "2026-10-09T12:00:00+08:00",
    review_state: "reviewed",
    source_url: null,
  },
];

/* ------------------------------------------------------------------ scenarios */

function jobHealthy() {
  return {
    job_name: "refresh_quotes",
    label: "行情日线采集",
    state: "success" as const,
    last_success_at: "2026-10-09T18:05:00+08:00",
    next_run_at: "2026-10-12T18:00:00+08:00",
    counters: { requested: 8, validated: 8, changed: 2, unchanged: 6, failed: 0, outdated: 0, demo_excluded: 0 },
    detail: "已更新 2，未变化 6，失败 0。计数单位为标的数，不是数据库写入次数。",
    diagnostics: { provider: "design-demo provider", http_status: 200, retry_count: 0, raw: "requested=8 fetched=8 validated=8" },
  };
}

function jobDisclosure() {
  return {
    job_name: "collect_disclosures",
    label: "公告采集",
    state: "success" as const,
    last_success_at: "2026-10-09T18:02:00+08:00",
    next_run_at: "2026-10-12T17:00:00+08:00",
    counters: { requested: 8, validated: 8, changed: 1, unchanged: 7, failed: 0, outdated: 0, demo_excluded: 0 },
    detail: "8 个来源全部检查完成；新增 1 条，去重跳过 0 条。",
    diagnostics: { provider: "design-demo disclosure source", http_status: 200, retry_count: 0, raw: "sources=8 ok=8" },
  };
}

function jobOutage() {
  return {
    job_name: "collect_disclosures",
    label: "公告采集",
    state: "failed" as const,
    last_success_at: "2026-10-08T18:02:00+08:00",
    next_run_at: "2026-10-12T17:00:00+08:00",
    counters: { requested: 8, validated: 0, changed: 0, unchanged: 0, failed: 8, outdated: 0, demo_excluded: 0 },
    detail: "8 个来源全部失败：本轮公告检查未完成，不能判断是否有重大公告。",
    diagnostics: {
      provider: "design-demo disclosure source",
      http_status: 503,
      retry_count: 3,
      raw: "upstream returned 503 for 8/8 sources after 3 retries",
    },
  };
}

function jobStale() {
  return {
    job_name: "refresh_quotes",
    label: "行情日线采集",
    state: "partial" as const,
    last_success_at: "2026-10-08T18:05:00+08:00",
    next_run_at: "2026-10-12T18:00:00+08:00",
    counters: { requested: 8, validated: 3, changed: 0, unchanged: 3, failed: 5, outdated: 3, demo_excluded: 0 },
    detail: "成功 3，失败 5，过期 3。失败标的保留上一有效交易日价格并标记过期；未用演示数据填充。",
    diagnostics: {
      provider: "design-demo provider",
      http_status: 408,
      retry_count: 2,
      raw: "validated=3 failed=5 outdated=3 demo_excluded=0",
    },
  };
}

export function buildScenario(scenario: ScenarioKey): AppData {
  const outage = scenario === "source_outage";
  const snapshotOnly = scenario === "screenshot_only";

  const holdings = snapshotOnly ? HOLDINGS_SNAPSHOT_ONLY : outage ? HOLDINGS_STALE : HOLDINGS_VERIFIED;

  const events: MarketEvent[] = (() => {
    if (scenario === "event_found") return [EVENT_REPLAY, EVENT_ARCHIVE];
    if (scenario === "duplicate_event") return [EVENT_REPLAY, EVENT_CORRECTION, EVENT_ARCHIVE];
    if (scenario === "source_outage") return [EVENT_STALE_PRICE];
    if (scenario === "screenshot_only") return [];
    return [EVENT_ARCHIVE];
  })();

  const health = {
    checked_at: NOW,
    trading_day: TRADING_DAY,
    quote_coverage: outage
      ? { covered: 3, expected: 8 }
      : snapshotOnly
        ? { covered: 0, expected: 3 }
        : { covered: 8, expected: 8 },
    disclosure_coverage: outage ? { covered: 0, expected: 8 } : { covered: 8, expected: 8 },
    account_coverage: snapshotOnly ? { connected: 0, known: 1 } : { connected: 1, known: 1 },
    jobs: outage ? [jobStale(), jobOutage()] : snapshotOnly ? [jobStale()] : [jobHealthy(), jobDisclosure()],
    is_demo: true,
  };

  const verifiedMarketValue = snapshotOnly
    ? null
    : outage
      ? null
      : holdings.reduce((sum, h) => sum + (h.market_value ?? 0), 0);

  // Concentration is only computable when every position has an eligible price.
  const pricedValues = holdings.map((h) => h.market_value).filter((v): v is number => v !== null);
  const concentrationWeight =
    snapshotOnly || outage || pricedValues.length !== holdings.length || !verifiedMarketValue
      ? null
      : Math.max(...pricedValues) / verifiedMarketValue;

  const concentrationNote = snapshotOnly
    ? "无法核算（缺少账户余额与当日合格报价）"
    : outage
      ? "无法核算（存在无合格报价的持仓）"
      : `单只最高占比约 ${((concentrationWeight ?? 0) * 100).toFixed(1)}%，超过 40% 复核线`;

  const review_due = snapshotOnly
    ? []
    : [
        { symbol: "600519", name: "贵州茅台", due_at: "2026-10-12", reason: "距上次研究结论超过 30 天，需复核需求周期假设" },
        { symbol: "688981", name: "中芯国际", due_at: "2026-10-15", reason: "尚未建立研究假设，等待首轮筛选证据" },
      ];

  const priorityItems = events.filter((e) => e.severity === "high" || e.severity === "critical");

  return {
    scenario,
    health,
    today_brief: {
      headline: priorityItems.length === 0 ? "今天没有需要你处理的重大变化" : "今天需要你判断的事",
      check_scope: snapshotOnly
        ? "尚未建立完整账户连接。当前展示的资产仅来自历史截图，无法计算整体现金比例。"
        : outage
          ? "公告采集失败，今天的事件检查不完整；不能判断是否有重大公告。"
          : "已检查持仓 3 支、自选 6 支；覆盖 8/8 个标的的合格报价与公告来源。",
      priority_items: priorityItems,
      portfolio_summary: {
        verified_market_value: verifiedMarketValue,
        account_coverage_ratio: snapshotOnly ? null : 1,
        quote_coverage_ratio: outage ? 3 / 8 : snapshotOnly ? 0 : 1,
        concentration_weight: concentrationWeight,
        concentration_note: concentrationNote,
        caveat:
          "不能将部分持仓截图形成的「现金占比」视为完整组合现金仓位；约 15 万元总投资资产中未核实部分不进入本页任何计算。",
      },
    },
    accounts: snapshotOnly ? [ACCOUNT_SNAPSHOT_ONLY] : [ACCOUNT_CONNECTED],
    holdings,
    watchlist: WATCHLIST,
    events,
    research: { "000538": DOSSIER_000538, "159567": DOSSIER_159567 },
    opportunities: OPPORTUNITIES,
    decisions: DECISIONS,
    notifications: sniffNotifications(scenario),
    review_due,
  };
}

function sniffNotifications(scenario: ScenarioKey): NotificationItem[] {
  if (scenario === "healthy") return NOTIFICATIONS_BASE.map((n) => ({ ...n, level: 3 as const, review_state: "reviewed" as const }));
  if (scenario === "source_outage") {
    return [
      {
        id: "ntf-outage",
        level: 1,
        title: "公告采集失败：今天的检查未完成",
        detail: "8 个来源全部失败，上次成功为 2026-10-08 18:02。这属于「检查未完成」，不等于「暂无大事」。",
        symbol: null,
        created_at: "2026-10-09T18:02:00+08:00",
        review_state: "unread",
        source_url: null,
      },
      ...NOTIFICATIONS_BASE.slice(0, 1),
    ];
  }
  if (scenario === "duplicate_event") {
    return [
      {
        ...NOTIFICATIONS_BASE[0],
        detail: "同一公告被重复抓取，系统只保留 1 条并保留已核查状态；更正公告作为独立版本单独提醒。",
      },
      {
        id: "ntf-rev",
        level: 1,
        title: "同一事项出现更正版本",
        detail: "源站修订形成新版本，已关联到原事件（evt-0001），未静默覆盖。",
        symbol: "000538",
        created_at: "2026-10-09T17:21:03+08:00",
        review_state: "unread",
        source_url: null,
      },
      ...NOTIFICATIONS_BASE.slice(1),
    ];
  }
  if (scenario === "screenshot_only") {
    return [
      {
        id: "ntf-noacc",
        level: 1,
        title: "尚未建立完整账户连接",
        detail: "当前资产仅来自历史截图；无法计算整体现金比例、今日回报与风险敞口。",
        symbol: null,
        created_at: NOW,
        review_state: "unread",
        source_url: null,
      },
    ];
  }
  return NOTIFICATIONS_BASE;
}

export const SCENARIO_LABELS: Record<ScenarioKey, string> = {
  healthy: "正常且完整（无高优先级变化）",
  event_found: "重要事件有证据",
  duplicate_event: "同一公告反复抓取 + 更正版本",
  source_outage: "上游全部失效（检查未完成）",
  screenshot_only: "仅有历史截图（覆盖不全）",
};
