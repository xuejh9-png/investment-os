/**
 * 「今日」— the daily brief. Must answer three questions within ~10 seconds:
 *   ① what is most worth judging today, ② what evidence those judgements need,
 *   ③ whether the system actually completed its checks.
 */

import { useMemo, useState } from "react";
import { ListFilter, Radar, RefreshCw } from "lucide-react";
import { cn } from "../lib/cn";
import { useApp } from "../state/app";
import { api } from "../api/client";
import { formatDateTime, formatMoney, formatSignedPercent, EM_DASH, UNKNOWN } from "../lib/format";
import { HEADLINE_INDEXES, changeToneClass, formatQuotePrice, quoteSymbolsFromData } from "../lib/quotes";
import { useQuoteBoard } from "../lib/useQuoteBoard";
import { Card, EmptyState, SectionHeader, StatusBar, Tag, LinkButton, ProvenanceChip } from "../components/ui";
import { EventCard } from "../components/EventCard";
import { PageFrame } from "../components/PageFrame";
import type { Route } from "../router";
import type { EventReviewState, JobState, QuoteBoard } from "../types";

type TimelineFilter = "all" | "unread" | "reviewed";

const JOB_STATE_LABEL: Record<JobState, { label: string; tone: "ok" | "warn" | "neutral" }> = {
  success: { label: "已完成", tone: "ok" },
  partial: { label: "部分完成", tone: "warn" },
  failed: { label: "失败", tone: "warn" },
  running: { label: "进行中", tone: "neutral" },
  idle: { label: "待运行", tone: "neutral" },
  paused: { label: "已暂停", tone: "warn" },
  not_configured: { label: "未配置", tone: "warn" },
};

export function Today({ navigate }: { navigate: (route: Route) => void }) {
  const { data, eventStates, setEventState, setPaletteOpen } = useApp();
  const [filter, setFilter] = useState<TimelineFilter>("all");
  const [showDiagnostics, setShowDiagnostics] = useState(false);

  const brief = data.today_brief;
  const isOutage = data.health.disclosure_coverage.covered === 0;
  const isSnapshotOnly = data.health.account_coverage.connected === 0;
  const quote = data.health.quote_coverage;
  const quoteSymbols = useMemo(() => quoteSymbolsFromData(data), [data]);
  const quoteState = useQuoteBoard(quoteSymbols);

  const stateOf = (id: string, fallback: EventReviewState): EventReviewState => eventStates[id] ?? fallback;

  const timeline = useMemo(() => {
    const all = data.events.filter((e) => e.severity === "high" || e.severity === "critical");
    const low = data.events.filter((e) => e.severity === "medium" || e.severity === "low");
    const match = (e: (typeof data.events)[number]) => {
      const st = stateOf(e.id, e.review_state);
      if (filter === "unread") return st === "unread";
      if (filter === "reviewed") return st !== "unread";
      return true;
    };
    return { high: all.filter(match), low: low.filter(match) };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data.events, eventStates, filter]);

  const openResearch = (symbol: string) => navigate({ name: "research", symbol });

  const isDemoMode = api.mode === "design_fixture";


  return (
    <PageFrame
      eyebrow="每日投资简报"
      title={
        <>
          {brief.headline}
          <span className="ml-2 align-middle text-sm font-normal text-text-muted">（正式估值用日线）</span>
        </>
      }
      description={
        <>
          正式估值用日线报价（{data.health.trading_day}）；盘中参考
          {quoteState.board
            ? ` ${quoteState.board.market_state_label} · ${formatDateTime(quoteState.board.fetched_at)}`
            : "读取中"}
          ，不进入正式估值。
          <br />
          优先呈现投资假设变化和待核实证据，而不是开盘涨跌。每条都给出对象、事实、来源、核心变量与需要验证的动作。
        </>
      }
    >
      {/* 1. data completeness / failure state — always visible, never just "已完成" */}
      <div className="mb-4">
        {isSnapshotOnly ? (
          <StatusBar tone="warn" title="尚未建立完整账户连接" right="演示状态 · 待核验">
            当前展示的资产仅来自历史截图，无法计算整体现金比例、今日回报与风险敞口。
          </StatusBar>
        ) : isOutage ? (
          <StatusBar tone="warn" title="公告采集失败，今天的事件检查不完整" right="检查未完成 ≠ 暂无大事">
            不能判断是否有重大公告。上次成功：{formatDateTime(data.health.jobs.find((j) => j.label.includes("公告"))?.last_success_at)}。
          </StatusBar>
        ) : (
          <StatusBar
            tone="ok"
            title={`已检查持仓 ${data.holdings.length} 支、自选 ${data.watchlist.length} 支`}
            right={`数据截至 ${formatDateTime(data.health.checked_at)}`}
          >
            合格报价 {quote.covered}/{quote.expected} · 公告来源 {data.health.disclosure_coverage.covered}/
            {data.health.disclosure_coverage.expected} · 交易日 {data.health.trading_day}
          </StatusBar>
        )}
      </div>

      <QuoteStrip
        board={quoteState.board}
        error={quoteState.error}
        onRefresh={quoteState.refresh}
        navigate={navigate}
      />

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_300px]">
        {/* ---------------- main column ---------------- */}
        <div className="min-w-0 space-y-6">
          {/* 2. priority items */}
          <section>
            <SectionHeader
              title="优先处理"
              hint="排序逻辑：相关性 × 影响程度 × 未处理程度，不是新闻时间顺序"
              right={`${brief.priority_items.length} 条需要判断`}
            />
            {brief.priority_items.length === 0 ? (
              <EmptyState
                icon={<Radar size={20} />}
                title="今天没有需要你处理的重大变化"
                hint={
                  isOutage
                    ? "但公告采集失败，本次检查不完整，不能据此认为「无事发生」。"
                    : "已按当前规则完成检查，暂无符合条件的高优先级变化。系统不会为填满页面编造新闻。"
                }
              />
            ) : (
              <div className="space-y-2.5">
                {brief.priority_items.map((event) => (
                  <EventCard
                    key={event.id}
                    event={event}
                    state={stateOf(event.id, event.review_state)}
                    onSetState={(s) => setEventState(event.id, s)}
                    onOpenResearch={openResearch}
                  />
                ))}
              </div>
            )}
          </section>

          {/* 3. event timeline */}
          <section>
            <SectionHeader
              title="事件时间线"
              hint="按可信度与时间排序，低优先级默认折叠"
              right={
                <div className="flex items-center gap-1">
                  <ListFilter size={13} />
                  {(
                    [
                      ["all", "全部"],
                      ["unread", "待复核"],
                      ["reviewed", "已核对"],
                    ] as const
                  ).map(([key, label]) => (
                    <button
                      key={key}
                      type="button"
                      onClick={() => setFilter(key)}
                      className={cn(
                        "rounded-control px-1.5 py-0.5 text-sm transition-colors duration-150",
                        filter === key ? "bg-nav-selected font-semibold text-text" : "text-text-muted hover:bg-hover",
                      )}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              }
            />

            <Card className="p-0">
              {timeline.high.length === 0 && timeline.low.length === 0 ? (
                <div className="px-3.5 py-4 text-sm text-text-muted">
                  {isOutage
                    ? "检查未完成：本轮没有可确认的事件，但这不代表没有变化。"
                    : "本次过滤条件下没有条目。切换「全部」查看已核对的历史条目。"}
                </div>
              ) : (
                <ul className="divide-y divide-line">
                  {[...timeline.high, ...timeline.low].map((event, index) => {
                    const st = stateOf(event.id, event.review_state);
                    const low = index >= timeline.high.length;
                    return (
                      <li key={event.id} className="flex items-center gap-3 px-3.5 py-2.5">
                        <span
                          className={cn(
                            "h-1.5 w-1.5 shrink-0 rounded-full",
                            event.severity === "critical" || event.severity === "high" ? "bg-warn" : "bg-line",
                          )}
                        />
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-base text-text">{event.fact.split("；")[0]}</span>
                          <span className="mt-0.5 block text-2xs text-text-muted">
                            {event.symbol} · {event.event_type} · {formatDateTime(event.collected_at)}
                            {low ? " · 低优先级留档" : ""}
                          </span>
                        </span>
                        <Tag tone={st === "unread" ? "warn" : "ok"} className="shrink-0">
                          {st === "unread" ? "待复核" : st === "reviewed" ? "已核查" : "已暂缓"}
                        </Tag>
                        <LinkButton onClick={() => openResearch(event.thesis_symbol ?? event.symbol)} className="shrink-0">
                          详情 →
                        </LinkButton>
                      </li>
                    );
                  })}
                </ul>
              )}
            </Card>
            <p className="mt-2 text-2xs text-text-muted">
              同一公告重复抓取只保留 1 条；人工已核查状态不会因为重复抓取而丢失。公告更正则作为独立版本，关联原事件。
            </p>
          </section>

          {/* 4. background run summary */}
          <section>
            <SectionHeader
              title="系统后台运行"
              hint="手动刷新只是补跑通道；后台自动任务才是默认路径"
              right={
                <button
                  type="button"
                  onClick={() => setShowDiagnostics(!showDiagnostics)}
                  className="text-sm text-text-muted transition-colors duration-150 hover:text-text-secondary"
                >
                  {showDiagnostics ? "收起技术诊断" : "技术诊断"}
                </button>
              }
            />
            <Card className="divide-y divide-line">
              {data.health.jobs.map((job) => {
                const meta = JOB_STATE_LABEL[job.state];
                return (
                  <div key={job.job_name} className="px-3.5 py-2.5">
                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                      <span className="text-base font-medium text-text">{job.label}</span>
                      <Tag tone={meta.tone === "neutral" ? "neutral" : meta.tone}>{meta.label}</Tag>
                      <span className="text-2xs text-text-muted">
                        最近成功 {formatDateTime(job.last_success_at)} · 下次计划 {formatDateTime(job.next_run_at)}
                      </span>
                    </div>
                    <p className="mt-1 text-sm text-text-secondary">{job.detail}</p>
                    {showDiagnostics && job.diagnostics ? (
                      <pre className="mt-1.5 overflow-x-auto rounded-control border border-line bg-surface-2 p-2 font-mono text-2xs text-text-secondary">
{`provider: ${job.diagnostics.provider}
http_status: ${job.diagnostics.http_status ?? "—"}
retry_count: ${job.diagnostics.retry_count}
per_symbol_counters: 未记录（旧数据没有这个口径，不展示以免误导）
raw: ${job.diagnostics.raw}`}
                      </pre>
                    ) : null}
                  </div>
                );
              })}
            </Card>
            <p className="mt-2 text-2xs text-text-muted">
              原始字段（provider、HTTP 状态、重试次数）只出现在技术诊断里，日常页面不暴露。
            </p>
          </section>
        </div>

        {/* ---------------- side column ---------------- */}
        <aside className="space-y-4">
          <Card className="p-3.5">
            <h2 className="mb-2 text-base font-semibold text-text">组合快照</h2>
            <div className="text-sm text-text-muted">已核实账户市值</div>
            <div className="metric text-2xl font-semibold tracking-[-0.02em] text-text">
              {formatMoney(brief.portfolio_summary.verified_market_value)}
            </div>
            <p className="mt-0.5 text-2xs text-text-muted">
              {brief.portfolio_summary.verified_market_value === null
                ? "来源未确认，因此不展示总资产收益率"
                : isDemoMode
                  ? "仅统计已核实账户；演示数据"
                  : "仅统计已核实的持仓市值，不含未覆盖账户与现金"}
            </p>

            <dl className="mt-3 space-y-1.5 border-t border-line pt-2.5 text-base">
              <Row
                label="账户覆盖率"
                value={
                  brief.portfolio_summary.account_coverage_ratio === null
                    ? UNKNOWN
                    : `${data.health.account_coverage.connected}/${data.health.account_coverage.known}${
                        data.health.account_coverage.connected === 0 ? "（尚无券商连接）" : ""
                      }`
                }
              />
              <Row
                label="日线报价覆盖"
                value={
                  brief.portfolio_summary.quote_coverage_ratio === null
                    ? UNKNOWN
                    : `${Math.round(brief.portfolio_summary.quote_coverage_ratio * 100)}%`
                }
              />
              <Row
                label="盘中参考"
                value={
                  quoteState.board
                    ? `${quoteState.board.market_state_label} · ${quoteState.board.quotes.length} 个`
                    : "读取中"
                }
              />
              <Row
                label="组合集中度"
                value={
                  brief.portfolio_summary.concentration_weight === null
                    ? "待核算"
                    : `${(brief.portfolio_summary.concentration_weight * 100).toFixed(1)}%`
                }
              />
            </dl>

            <p className="mt-2 border-t border-line pt-2 text-2xs leading-[16px] text-text-muted">
              {brief.portfolio_summary.concentration_note}
            </p>
            <p className="mt-1 text-2xs leading-[16px] text-text-muted">
              盘中参考价只用于观察，不进入正式估值；日线报价与持仓市值仍以账本为准。
            </p>

            <p className="mt-2.5 rounded-control border border-warn-soft bg-warn-bg p-2 text-2xs leading-[16px] text-warn">
              {brief.portfolio_summary.caveat}
            </p>
          </Card>

          <Card className="p-3.5">
            <h2 className="mb-2 text-base font-semibold text-text">今天系统做了什么</h2>
            <dl className="space-y-1.5 text-base">
              <Row label="账户同步" value={<Tag tone="warn">导出文件路径</Tag>} />
              <Row
                label="公告追踪"
                value={<Tag tone={isOutage ? "warn" : "ok"}>{isOutage ? "失败" : "已完成"}</Tag>}
              />
              <Row label="AI 研究" value={<Tag tone="neutral">未运行（0 次调用）</Tag>} />
              <Row
                label="下次运行"
                value={
                  <span className="text-2xs text-text-muted">
                    {data.health.jobs[0]?.next_run_at ? formatDateTime(data.health.jobs[0].next_run_at) : EM_DASH}
                  </span>
                }
              />
            </dl>
            <p className="mt-2 text-2xs leading-[16px] text-text-muted">
              无新增决策价值的事件时，AI 调用为 0；规则扫描与数据采集照常运行。
            </p>
          </Card>

          <Card className="p-3.5">
            <h2 className="mb-2 text-base font-semibold text-text">数据质量</h2>
            <div className="space-y-2">
              <QualityLine label="行情" covered={quote.covered} expected={quote.expected} />
              <QualityLine
                label="公告来源"
                covered={data.health.disclosure_coverage.covered}
                expected={data.health.disclosure_coverage.expected}
              />
            </div>
            <ProvenanceChip
              className="mt-2.5"
              provenance={{
                kind: isDemoMode ? "design_fixture" : "computed_rule",
                label: isDemoMode
                  ? "设计演示 fixture（与真实数据库完全隔离）"
                  : "本机 SQLite 账本（只读）；演示报价已在读取时排除",
                source_ref: null,
                as_of: data.health.checked_at,
                checked_at: data.health.checked_at,
                is_demo: isDemoMode,
              }}
            />
            <button
              type="button"
              onClick={() => setPaletteOpen(true)}
              className="mt-2 text-sm text-accent transition-opacity duration-150 hover:opacity-75"
            >
              按 ⌘K 跳到任意标的或研究页 →
            </button>
          </Card>
        </aside>
      </div>
    </PageFrame>
  );
}

/**
 * A compact, always-visible intraday strip on the first page.
 *
 * Only the three headline indexes live here; individual holdings/watchlist symbols
 * belong to the full quotes page ("查看全部行情"). The strip is the only place on
 * Today that shows live-ish prices, and it says so: 60-second cadence, provider,
 * timestamp, and "不进入正式估值" on every render.
 */
function QuoteStrip({
  board,
  error,
  onRefresh,
  navigate,
}: {
  board: QuoteBoard | null;
  error: string | null;
  onRefresh: () => void;
  navigate: (route: Route) => void;
}) {
  // 首页只放三大指数：个股与其余标的都在「查看全部行情」里。
  // 不用 slice(0, N)：行情请求里持仓排在前面，之前就是这样把个股混进首页的。
  const quotes = HEADLINE_INDEXES.flatMap((symbol) => {
    const matched = board?.quotes.find((item) => item.symbol === symbol);
    return matched ? [matched] : [];
  });
  return (
    <Card className="mb-4 p-3.5" as="div">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <span className="text-sm font-semibold text-text">盘中参考</span>
          <Tag tone={board ? "ok" : "warn"}>{board?.market_state_label ?? "读取中"}</Tag>
          <span className="text-2xs text-text-muted">
            {board
              ? `${formatDateTime(board.fetched_at)} · ${board.providers.join("、") || "提供方未知"} · 不进入正式估值`
              : "正在读取盘中行情…"}
          </span>
        </div>
        <div className="flex items-center gap-3">
          <LinkButton onClick={onRefresh} ariaLabel="刷新盘中参考价">
            <RefreshCw size={13} /> 刷新
          </LinkButton>
          <LinkButton onClick={() => navigate({ name: "quotes" })} className="text-accent">
            查看全部行情 →
          </LinkButton>
        </div>
      </div>

      {error ? (
        <p className="text-sm text-warn">盘中行情暂不可用：{error}。正式估值不受影响。</p>
      ) : quotes.length ? (
        <div data-testid="quote-strip" className="grid gap-2 sm:grid-cols-3">
          {quotes.map((item) => (
            <div
              key={item.symbol}
              data-testid="quote-strip-card"
              className="rounded-control border border-line bg-surface-2 px-2.5 py-2"
            >
              <div className="flex items-baseline justify-between gap-2">
                <span className="truncate text-sm font-semibold text-text">{item.name}</span>
                <span className={`metric text-md font-semibold ${changeToneClass(item.change_pct)}`}>
                  {formatQuotePrice(item.price)}
                </span>
              </div>
              <div className="mt-0.5 flex items-center justify-between text-2xs text-text-muted">
                <span>{item.symbol}</span>
                <span className={changeToneClass(item.change_pct)}>{formatSignedPercent(item.change_pct, 2)}</span>
              </div>
            </div>
          ))}
        </div>
      ) : (
        <p className="text-sm text-text-muted">
          暂无三大指数的盘中报价；不会用 0 或昨天收盘价替代。个股与其余标的见「查看全部行情」。
        </p>
      )}
    </Card>
  );
}

function Row({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-3">
      <dt className="shrink-0 text-sm text-text-muted">{label}</dt>
      <dd className="min-w-0 text-right text-base text-text">{value}</dd>
    </div>
  );
}

function QualityLine({ label, covered, expected }: { label: string; covered: number; expected: number }) {
  const ratio = expected === 0 ? 0 : covered / expected;
  const tone = ratio === 1 ? "bg-ok" : ratio === 0 ? "bg-warn" : "bg-accent";
  return (
    <div>
      <div className="mb-1 flex items-baseline justify-between text-sm">
        <span className="text-text-muted">{label}</span>
        <span className="metric text-text-secondary">
          {covered}/{expected}
        </span>
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-surface-2">
        <div className={cn("h-full rounded-full transition-[width] duration-180", tone)} style={{ width: `${Math.round(ratio * 100)}%` }} />
      </div>
    </div>
  );
}
