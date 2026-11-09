/**
 * 「研究」— index list plus a single-stock workbench.
 *
 * Reading order is fixed (UI Constitution §5.3 / PRD §4.3): one-line thesis → verified
 * facts → valuation scenarios → counterarguments → latest event vs. prior thesis →
 * version history. Facts, inferences and hypotheses are visually separated, and every
 * figure carries a source. Long AI output is summarised first, never a ten-screen text box.
 */

import { useMemo, useState } from "react";
import { BookMarked, Clock, FileWarning, FlaskConical, Layers, ShieldAlert, Sparkles } from "lucide-react";
import { cn } from "../lib/cn";
import { useApp } from "../state/app";
import { formatDateTime, EM_DASH, UNKNOWN } from "../lib/format";
import { Card, EmptyState, EvidenceLink, SectionHeader, Tag, LinkButton, ProvenanceChip } from "../components/ui";
import { PageFrame } from "../components/PageFrame";
import { EventCard } from "../components/EventCard";
import { MispricingWorkbench } from "../components/MispricingWorkbench";
import { CompanyFactsPanel } from "../components/CompanyFactsPanel";
import { useCompanyPanel } from "../hooks/useCompanyPanel";
import { archiveCandidate, readQueue, type QueueEntry } from "../lib/researchQueue";
import { fmtAmount, fmtNum } from "../lib/useResearchBoard";
import type { Route } from "../router";
import type { ResearchState, WatchItem } from "../types";

const STATE_ORDER: ResearchState[] = ["undiscovered", "screening", "deep_research", "tracking", "paused", "thesis_broken"];

const STATE_LABEL: Record<ResearchState, string> = {
  undiscovered: "待发现",
  screening: "初步筛选",
  deep_research: "深度研究",
  tracking: "持续跟踪",
  paused: "暂停",
  thesis_broken: "假设失效",
};

export function Research({ route, navigate }: { route: Route; navigate: (route: Route) => void }) {
  const { data, eventStates, setEventState, backendMode } = useApp();
  const [stateFilter, setStateFilter] = useState<ResearchState | "all">("all");
  const [lookupSymbol, setLookupSymbol] = useState("");
  const [queue, setQueue] = useState(() => {
    try { return { entries: readQueue(window.localStorage, backendMode), error: "" }; }
    catch (e) { return { entries: [] as QueueEntry[], error: e instanceof Error ? e.message : "待研究列表未读取" }; }
  });
  const pending = new Map(queue.entries.filter(e => e.active).map(e => [e.candidate.symbol, e]));
  const watchlist = useMemo(() => {
    const merged = new Map<string, WatchItem>(data.watchlist.map(w => [w.symbol, w]));
    for (const entry of queue.entries.filter(e => e.active)) {
      const c = entry.candidate;
      if (!merged.has(c.symbol)) merged.set(c.symbol, {
        symbol: c.symbol, name: c.name, market: "CN", asset_type: "stock", source: "local_watchlist",
        research_state: "screening", last_sync: entry.addedAt, thesis_id: null, theme: "机会初筛 · 人工确认",
      });
    }
    return [...merged.values()];
  }, [data.watchlist, queue.entries]);
  const removePending = (symbol: string) => {
    try { setQueue({ entries: archiveCandidate(window.localStorage, backendMode, symbol), error: "" }); }
    catch (e) { setQueue(prev => ({ ...prev, error: e instanceof Error ? e.message : "未能移出待研究" })); }
  };

  const rows = useMemo(() => {
    return watchlist.filter((w) => (stateFilter === "all" ? true : w.research_state === stateFilter));
  }, [watchlist, stateFilter]);

  const { panel, error: panelError, loading: panelLoading } = useCompanyPanel(route.symbol);

  /* ---------------- detail view ---------------- */
  if (route.symbol) {
    const dossier = data.research[route.symbol];
    const holding = data.holdings.find((h) => h.symbol === route.symbol);
    const watch = watchlist.find((w) => w.symbol === route.symbol);
    const origin = queue.entries.find(e => e.candidate.symbol === route.symbol);
    const name = dossier?.name ?? holding?.name ?? watch?.name ?? route.symbol;

    if (!dossier) {
      return (
        <PageFrame
          eyebrow={`研究 / ${route.symbol}`}
          title={`${name} · 尚未建立研究假设`}
          description="系统不会自动生成结论。只有在你建立研究卡之后，才开始追踪与复核。"
        >
          {origin ? <ScreeningOrigin entry={origin} /> : null}
          <EmptyState
            icon={<FileWarning size={20} />}
            title="该标的还没有研究卡"
            hint={`当前状态：${STATE_LABEL[watch?.research_state ?? "undiscovered"]}。可以保留用户原始观点，不会自动编造三情景目标价。`}
          />
          {watch?.asset_type !== "etf" ? (
            <>
              <CompanyFactsPanel panel={panel} error={panelError} loading={panelLoading} />
              <MispricingWorkbench key={route.symbol} symbol={route.symbol} panel={panel} />
            </>
          ) : null}
          <div className="mt-4">
            <LinkButton onClick={() => navigate({ name: "research" })}>返回研究索引 →</LinkButton>
          </div>
        </PageFrame>
      );
    }

    return (
      <PageFrame
        eyebrow={`公司研究 / ${dossier.name}`}
        title={`${dossier.name} · 投资研究`}
        description="事实、推断、假设与反证分开呈现；每个数字可追溯。页面不预填「可以买入」。"
        actions={
          <div className="text-right">
            <div className="text-2xs text-text-muted">
              最后分析：{dossier.last_analysis_at ? formatDateTime(dossier.last_analysis_at) : EM_DASH}
            </div>
            <div className="text-2xs text-text-muted">数据状态：待核验</div>
          </div>
        }
      >
        {origin ? <ScreeningOrigin entry={origin} /> : null}
        <div className="mb-4 flex flex-wrap items-center gap-2">
          <Tag tone="neutral">{dossier.symbol}</Tag>
          <Tag tone="accent">{STATE_LABEL[dossier.research_state]}</Tag>
          {dossier.asset_type === "etf" ? <Tag tone="neutral">ETF 模板</Tag> : null}
          {dossier.valuation.computable ? null : (
            <Tag tone="warn" title={dossier.valuation.blocked_reason ?? ""}>
              最新资料未接入
            </Tag>
          )}
          <LinkButton onClick={() => navigate({ name: "research" })} className="ml-auto text-text-muted">
            返回研究索引
          </LinkButton>
        </div>

        {dossier.asset_type !== "etf" ? (
          <CompanyFactsPanel panel={panel} error={panelError} loading={panelLoading} />
        ) : null}
        {dossier.asset_type !== "etf" ? <MispricingWorkbench key={dossier.symbol} symbol={dossier.symbol} panel={panel} /> : null}

        {/* ① one-line thesis, user's own words first */}
        <Card className="mb-4 p-3.5">
          <div className="mb-1.5 flex items-center gap-2">
            <Sparkles size={14} className="text-text-muted" />
            <span className="text-sm font-semibold text-text">一句话投资逻辑</span>
            <Tag tone={dossier.one_line_thesis_author === "user" ? "ok" : "warn"}>
              {dossier.one_line_thesis_author === "user" ? "用户原话优先" : "AI 草稿"}
            </Tag>
          </div>
          <p className="text-base leading-[21px] text-text">{dossier.one_line_thesis ?? "尚未填写"}</p>
        </Card>

        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_300px]">
          {/* main reading column */}
          <div className="min-w-0 space-y-4">
            <div className="grid gap-4 md:grid-cols-2">
              {/* ② verified facts */}
              <Card className="p-3.5">
                <SectionHeader title="① 已确认事实" hint="每一项需记录：原始来源 · 报告期 · 抓取时间" />
                <ul className="space-y-2.5">
                  {dossier.verified_facts.map((f) => (
                    <li key={f.label} className="border-b border-line pb-2 last:border-0 last:pb-0">
                      <div className="flex items-baseline justify-between gap-2">
                        <span className="text-sm font-semibold text-text">{f.label}</span>
                        <span className="text-2xs text-text-muted">{f.report_period}</span>
                      </div>
                      <p className="text-base text-text-secondary">{f.value}</p>
                      <p className="text-2xs text-text-muted">
                        来源：{f.source} · 抓取：{f.fetched_at === "—" ? EM_DASH : formatDateTime(f.fetched_at)}
                      </p>
                    </li>
                  ))}
                </ul>
              </Card>

              {/* ③ open questions */}
              <Card className="p-3.5">
                <SectionHeader title="② 需要检验的假设" hint="这些是研究问题，不是已验证的结论" />
                <ul className="list-disc space-y-1.5 pl-4 text-base text-text-secondary">
                  {dossier.open_questions.map((q) => (
                    <li key={q}>{q}</li>
                  ))}
                </ul>
              </Card>

              {/* ④ counterarguments */}
              <Card className="p-3.5">
                <SectionHeader title="③ 反方观点" hint="必须存在反对意见，而不是单纯总结" />
                <ul className="space-y-1.5">
                  {dossier.counterarguments.map((c) => (
                    <li key={c} className="flex gap-2 text-base text-text-secondary">
                      <ShieldAlert size={13} className="mt-[5px] shrink-0 text-warn" />
                      <span>{c}</span>
                    </li>
                  ))}
                </ul>
              </Card>

              {/* ⑤ valuation */}
              {dossier.etf_template ? (
                <Card className="p-3.5">
                  <SectionHeader title="④ ETF 研究模板" hint="不使用非金融企业的净现金 / PB 折价框架" />
                  <dl className="space-y-1.5 text-base">
                    {(
                      [
                        ["跟踪指数", dossier.etf_template.tracked_index],
                        ["前十大成分占比", dossier.etf_template.top10_weight],
                        ["溢折价", dossier.etf_template.premium_discount],
                        ["流动性", dossier.etf_template.liquidity],
                        ["管理费", dossier.etf_template.management_fee],
                        ["重叠度", dossier.etf_template.overlap_note],
                      ] as const
                    ).map(([k, v]) => (
                      <div key={k} className="flex items-baseline justify-between gap-3">
                        <dt className="shrink-0 text-sm text-text-muted">{k}</dt>
                        <dd className="text-right text-text-secondary">{v}</dd>
                      </div>
                    ))}
                  </dl>
                </Card>
              ) : (
                <Card className="p-3.5">
                  <SectionHeader title="④ 三情景估值" hint="仅在口径、参数、来源可用时才展示区间" />
                  <dl className="space-y-1.5 text-base">
                    <ScenarioRow label="保守情景" value={dossier.valuation.bear?.value ?? null} />
                    <ScenarioRow label="基准情景" value={dossier.valuation.base?.value ?? null} />
                    <ScenarioRow label="乐观情景" value={dossier.valuation.bull?.value ?? null} />
                  </dl>
                  {!dossier.valuation.computable ? (
                    <p className="mt-2.5 rounded-control border border-warn-soft bg-warn-bg p-2 text-2xs leading-[16px] text-warn">
                      {dossier.valuation.blocked_reason}
                    </p>
                  ) : null}
                </Card>
              )}
            </div>

            {/* ⑥ latest events vs prior thesis */}
            <Card className="p-3.5">
              <SectionHeader title="⑤ 最新事件与旧假设的关联" hint="前次观点是什么、发生了什么新事实、哪些变量变了、什么仍未知" />
              {dossier.events.length === 0 ? (
                <p className="text-sm text-text-muted">该标的暂无关联事件。</p>
              ) : (
                <div className="space-y-2.5">
                  {dossier.events.map((event) => (
                    <EventCard
                      key={event.id}
                      event={event}
                      state={eventStates[event.id] ?? event.review_state}
                      onSetState={(s) => setEventState(event.id, s)}
                      onOpenResearch={(symbol) => navigate({ name: "research", symbol })}
                    />
                  ))}
                </div>
              )}
            </Card>
          </div>

          {/* side column: versions, evidence, gaps */}
          <aside className="space-y-4">
            <Card className="p-3.5">
              <div className="mb-2 flex items-center gap-2">
                <Layers size={14} className="text-text-muted" />
                <h2 className="text-base font-semibold text-text">研究版本历史</h2>
              </div>
              <ol className="space-y-2.5">
                {dossier.versions.map((v) => (
                  <li key={v.version} className="border-l-2 border-line pl-2.5">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-semibold text-text">v{v.version}</span>
                      <Tag tone={v.author === "user" ? "ok" : "warn"}>{v.author === "user" ? "用户" : "AI 草稿"}</Tag>
                      <Tag tone={v.review_status === "approved" ? "ok" : "neutral"}>
                        {v.review_status === "approved" ? "已审核" : v.review_status === "pending_review" ? "待审核" : "草稿"}
                      </Tag>
                    </div>
                    <p className="mt-0.5 text-2xs text-text-muted">{formatDateTime(v.created_at)} · {v.rule_or_model_version}</p>
                    <p className="mt-0.5 text-sm text-text-secondary">{v.note}</p>
                  </li>
                ))}
              </ol>
              <p className="mt-2.5 border-t border-line pt-2.5 text-2xs leading-[16px] text-text-muted">
                审核状态由用户最终确定；用户未批准时，AI 结论不会覆盖已审核研究观点。保留完整审计轨迹。
              </p>
            </Card>

            <Card className="p-3.5">
              <div className="mb-2 flex items-center gap-2">
                <FlaskConical size={14} className="text-text-muted" />
                <h2 className="text-base font-semibold text-text">证据与来源入口</h2>
              </div>
              {dossier.events.some((e) => e.evidence.length > 0) ? (
                <ul className="space-y-2.5">
                  {dossier.events.flatMap((e) =>
                    e.evidence.map((ev) => (
                      <li key={`${e.id}-${ev.title}`} className="text-sm">
                        <div className="font-medium text-text">{ev.title}</div>
                        <div className="text-2xs text-text-muted">
                          {ev.source_name} · {formatDateTime(ev.published_at)}
                        </div>
                        <EvidenceLink url={ev.url} className="mt-1" />
                      </li>
                    )),
                  )}
                </ul>
              ) : (
                <p className="text-sm text-text-muted">尚无已核实的原文来源。缺来源的内容不会被列为「已核实事实」。</p>
              )}
            </Card>

            {holding ? (
              <Card className="p-3.5">
                <div className="mb-2 flex items-center gap-2">
                  <BookMarked size={14} className="text-text-muted" />
                  <h2 className="text-base font-semibold text-text">关联持仓</h2>
                </div>
                <dl className="space-y-1.5 text-base">
                  <div className="flex items-baseline justify-between">
                    <dt className="text-sm text-text-muted">数量</dt>
                    <dd className="metric">{holding.quantity.toLocaleString("zh-CN")}</dd>
                  </div>
                  <div className="flex items-baseline justify-between">
                    <dt className="text-sm text-text-muted">最新合格报价</dt>
                    <dd className="metric">
                      {holding.mark_price === null ? <span className="text-warn">不可用</span> : holding.mark_price.toFixed(4)}
                    </dd>
                  </div>
                  <div className="flex items-baseline justify-between">
                    <dt className="text-sm text-text-muted">市值</dt>
                    <dd className="metric">
                      {holding.market_value === null ? (
                        <span className="text-warn">缺失</span>
                      ) : (
                        `¥${holding.market_value.toLocaleString("zh-CN", { minimumFractionDigits: 2 })}`
                      )}
                    </dd>
                  </div>
                </dl>
                <ProvenanceChip provenance={holding.cost_provenance} className="mt-2.5" />
              </Card>
            ) : null}

            <Card className="p-3.5">
              <div className="mb-2 flex items-center gap-2">
                <Clock size={14} className="text-text-muted" />
                <h2 className="text-base font-semibold text-text">待补齐的资料</h2>
              </div>
              <ul className="list-disc space-y-1 pl-4 text-sm text-text-secondary">
                {dossier.verified_facts
                  .filter((f) => f.source.startsWith("待接入"))
                  .map((f) => (
                    <li key={f.label}>{f.label}</li>
                  ))}
                <li>正式财报（报告期 / 口径 / 来源）</li>
                <li>官方公告时间线</li>
              </ul>
            </Card>
          </aside>
        </div>
      </PageFrame>
    );
  }

  /* ---------------- index view ---------------- */
  return (
    <PageFrame
      eyebrow="研究索引"
      title="研究与观察池"
      description="观察池不是持仓。研究状态用可读标签表达；后台字段（priority / status / watching / None）不会出现在界面上。"
    >
      {queue.error ? <p role="alert" className="mb-3 text-sm text-warn">{queue.error}</p> : null}
      <Card className="mb-3 p-3.5">
        <SectionHeader title="打开单公司错价研究" hint="直接输入六位股票代码。没有已验证研究卡时，仍可使用手工情景模型；不会自动生成财报数值。" />
        <form
          className="flex flex-wrap items-center gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            const symbol = lookupSymbol.trim();
            if (/^\d{6}$/.test(symbol)) navigate({ name: "research", symbol });
          }}
        >
          <input
            aria-label="股票六位代码"
            inputMode="numeric"
            maxLength={6}
            placeholder="六位股票代码，如 600519"
            value={lookupSymbol}
            onChange={(e) => setLookupSymbol(e.target.value)}
            className="min-w-0 flex-1 rounded-control border border-line bg-surface-2 px-3 py-2 text-sm text-text"
          />
          <button
            type="submit"
            disabled={!/^\d{6}$/.test(lookupSymbol.trim())}
            className="rounded-control border border-line px-3 py-2 text-sm font-medium text-text hover:bg-hover disabled:opacity-40"
          >
            开始研究
          </button>
        </form>
      </Card>
      <div className="mb-3 flex flex-wrap items-center gap-1.5">
        <button
          type="button"
          onClick={() => setStateFilter("all")}
          className={cn(
            "rounded-control border border-line px-2 py-1 text-sm transition-colors duration-150",
            stateFilter === "all" ? "bg-nav-selected font-semibold text-text" : "text-text-muted hover:bg-hover",
          )}
        >
          全部（{watchlist.length}）
        </button>
        {STATE_ORDER.map((state) => {
          const count = watchlist.filter((w) => w.research_state === state).length;
          if (count === 0) return null;
          return (
            <button
              key={state}
              type="button"
              onClick={() => setStateFilter(state)}
              className={cn(
                "rounded-control border border-line px-2 py-1 text-sm transition-colors duration-150",
                stateFilter === state ? "bg-nav-selected font-semibold text-text" : "text-text-muted hover:bg-hover",
              )}
            >
              {STATE_LABEL[state]}（{count}）
            </button>
          );
        })}
      </div>

      <Card className="p-0">
        <ul className="divide-y divide-line">
          {rows.map((w) => (
            <li key={w.symbol} className="flex items-center">
              <button
                type="button"
                onClick={() => navigate({ name: "research", symbol: w.symbol })}
                className="flex w-full items-center gap-3 px-3.5 py-3 text-left transition-colors duration-150 hover:bg-surface-2"
              >
                <span className="min-w-0 flex-1">
                  <span className="block text-base font-semibold text-text">{w.name}</span>
                  <span className="block text-2xs text-text-muted">
                    {w.symbol} · {w.asset_type === "etf" ? "ETF" : "股票"} · {w.theme ?? UNKNOWN} · 来源：
                    {w.source === "broker_export" ? "券商导出" : w.source === "platform_api" ? "平台授权接口" : "本地自选"}
                    {w.last_sync ? ` · 同步 ${formatDateTime(w.last_sync)}` : " · 尚未同步"}
                  </span>
                </span>
                <Tag tone={w.research_state === "deep_research" ? "accent" : "neutral"}>{pending.has(w.symbol) && !data.research[w.symbol] ? "待研究" : STATE_LABEL[w.research_state]}</Tag>
                {data.research[w.symbol] ? (
                  <Tag tone="ok">已有研究卡</Tag>
                ) : (
                  <Tag tone="neutral">仅自选</Tag>
                )}
                <span className="shrink-0 text-sm text-accent">打开 →</span>
              </button>
              {pending.has(w.symbol) ? <button type="button" onClick={() => removePending(w.symbol)}
                aria-label={`移出待研究 ${w.name}`} title="仅移出待研究列表，保留首次选择记录、已有研究卡和估值草稿"
                className="mr-3 shrink-0 text-2xs text-text-muted hover:text-warn">移出待研究</button> : null}
            </li>
          ))}
        </ul>
      </Card>

      <p className="mt-3 text-2xs leading-[16px] text-text-muted">
        研究状态来自人工或规则判定，不是后台数据库字段的直出。ETF 与公司使用不同模板：选择 ETF 时切换为指数、成分、溢折价与流动性，不使用一般公司的资产折价卡。
      </p>
    </PageFrame>
  );
}

function ScreeningOrigin({ entry }: { entry: QueueEntry }) {
  const c = entry.candidate;
  return <Card className="mb-4 p-3.5">
    <SectionHeader title="机会初筛 · 人工确认记录" hint={`${entry.active ? "待研究" : "已移出待研究"} · 确认于 ${formatDateTime(entry.addedAt)}`} />
    {c.priority_reason ? <p className="mb-2 text-sm text-text-secondary">{c.priority_reason}</p> : null}
    <p className="text-sm text-text-secondary">{c.thesis}</p>
    <p className="mt-2 text-2xs text-text-muted">初筛参考价 {fmtNum(c.price)} 元 · 数据日 {c.data_as_of} · PB {fmtNum(c.pb)} · PE(TTM) {fmtNum(c.pe_ttm)} · 总市值 {fmtAmount(c.total_cap)} 元</p>
    <p className="mt-1 text-2xs text-text-muted">报告期 {c.financial_period ?? "UNKNOWN"} · 来源 {c.source} · 规则 {c.rule_version}</p>
    <p className="mt-2 text-sm text-warn">{c.risk}</p>
    <p className="mt-2 text-2xs text-text-muted">保留的是首次筛选时的信息，可能已过期；人工选择不构成软件投资建议，尚未生成深度研究结论。</p>
  </Card>;
}

function ScenarioRow({ label, value }: { label: string; value: string | null }) {
  return (
    <div className="flex items-baseline justify-between gap-3">
      <dt className="shrink-0 text-sm text-text-muted">{label}</dt>
      <dd className="text-right text-base">{value ? <span className="text-text">{value}</span> : <span className="text-text-muted">未计算</span>}</dd>
    </div>
  );
}
