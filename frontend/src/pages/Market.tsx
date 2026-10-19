/**
 * 「市场状态」— deterministic regime read, with the evidence on screen.
 *
 * Every number here comes from `investment_os/research/regime.py`. The page shows the
 * rule, the observed value and the verdict side by side, because a label without its
 * evidence is indistinguishable from an opinion.
 */

import { useMemo } from "react";
import { Activity, AlertTriangle, ArrowUpRight, CircleSlash, Gauge, Layers, Percent, Waves } from "lucide-react";
import { cn } from "../lib/cn";
import { Card, SectionHeader, StatusBar, Tag } from "../components/ui";
import { PageFrame } from "../components/PageFrame";
import { LineChart } from "../components/LineChart";
import { fmtNum, fmtPct, useResearchBoard } from "../lib/useResearchBoard";
import type { MarketState } from "../api/research";

const STATE_STYLE: Record<string, { chip: string; dot: string }> = {
  trend_up: { chip: "text-accent border-accent-soft bg-accent-bg", dot: "bg-accent" },
  risk_on_recovery: { chip: "text-accent border-accent-soft bg-accent-bg", dot: "bg-accent" },
  range: { chip: "text-text-secondary border-line bg-surface-2", dot: "bg-text-muted" },
  defensive: { chip: "text-warn border-warn-soft bg-warn-bg", dot: "bg-warn" },
  risk_off: { chip: "text-warn border-warn-soft bg-warn-bg", dot: "bg-warn" },
  overheated: { chip: "text-warn border-warn-soft bg-warn-bg", dot: "bg-warn" },
};

function MetricCell({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-card border border-line bg-surface px-3 py-2.5">
      <div className="text-2xs uppercase tracking-[0.06em] text-text-muted">{label}</div>
      <div className="mt-0.5 text-lg font-semibold tabular-nums tracking-[-0.01em] text-text">{value}</div>
      {hint ? <div className="mt-0.5 text-2xs text-text-muted">{hint}</div> : null}
    </div>
  );
}

function NotReady({ message }: { message: string }) {
  return (
    <Card className="p-6">
      <div className="flex items-start gap-3">
        <Activity className="mt-0.5 text-text-muted" size={18} />
        <div>
          <div className="text-md font-semibold text-text">研究数据正在生成</div>
          <p className="mt-1 text-base text-text-secondary">{message}</p>
          <p className="mt-2 text-sm text-text-muted">
            首次使用需要下载公开日线并运行策略实验，通常 30–60 秒。页面会自动刷新。
          </p>
        </div>
      </div>
    </Card>
  );
}

export function Market() {
  const { board, loading, error } = useResearchBoard();

  const market: MarketState | undefined = board?.market;
  const history = useMemo(() => market?.history ?? [], [market]);

  if (loading) {
    return (
      <PageFrame eyebrow="研究 / 市场状态" title="市场状态" description="读取本机研究数据…">
        <div className="h-40 animate-pulse rounded-card border border-line bg-surface-2" />
      </PageFrame>
    );
  }

  if (error) {
    return (
      <PageFrame eyebrow="研究 / 市场状态" title="市场状态" description="无法读取研究数据">
        <StatusBar tone="warn" title="未连接本地研究服务">
          {error}。请从桌面版打开；静态 HTML 预览不包含研究快照。
        </StatusBar>
      </PageFrame>
    );
  }

  if (!board || board.status !== "READY" || !market?.available) {
    return (
      <PageFrame eyebrow="研究 / 市场状态" title="市场状态" description="由确定性规则计算，不用模型生成">
        <NotReady message={board?.message ?? market?.reason ?? "快照尚未生成"} />
        {board?.build?.step ? <p className="mt-2 text-sm text-text-muted">当前步骤：{board.build.step}</p> : null}
      </PageFrame>
    );
  }

  const m = market.metrics!;
  const style = STATE_STYLE[market.label ?? "range"] ?? STATE_STYLE.range;
  const breadthPct = m.breadth_ma20 === null ? null : m.breadth_ma20 * 100;

  return (
    <PageFrame
      eyebrow="研究 / 市场状态"
      title="市场状态"
      description="用透明的确定性规则判断趋势、波动、量能与宽度；每个结论都能追溯到具体观测值。"
    >
      {/* headline */}
      <Card className="mb-4 overflow-hidden">
        <div className="flex flex-wrap items-start justify-between gap-4 p-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className={cn("inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-sm font-semibold", style.chip)}>
                <span className={cn("h-1.5 w-1.5 rounded-full", style.dot)} />
                {market.label_text}
              </span>
              <Tag tone="neutral">规则判定 · 非模型预测</Tag>
              {board.stale ? <Tag tone="warn">快照已过期</Tag> : null}
            </div>
            <div className="mt-2 flex flex-wrap items-baseline gap-x-3 gap-y-1 text-sm text-text-secondary">
              <span>数据日 <span className="tabular-nums font-medium text-text">{market.as_of}</span></span>
              <span className="text-text-muted">·</span>
              <span>{m.breadth_sample} 只有效日线</span>
              <span className="text-text-muted">·</span>
              <span>{market.source}</span>
            </div>
          </div>
          <div className="text-right">
            <div className="text-2xs uppercase tracking-[0.06em] text-text-muted">沪深300</div>
            <div className="text-2xl font-semibold tabular-nums tracking-[-0.02em] text-text">{fmtNum(m.close)}</div>
            <div className={cn("text-sm tabular-nums", (m.ret20 ?? 0) < 0 ? "text-down" : "text-up")}>
              20 日 {fmtPct(m.ret20)}
            </div>
          </div>
        </div>
      </Card>

      {/* metrics */}
      <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <MetricCell label="趋势分" value={`${market.trend_score! > 0 ? "+" : ""}${market.trend_score}`} hint="收盘/MA20 与 MA20/MA60" />
        <MetricCell label="MA20" value={fmtNum(m.ma20)} hint={`斜率 5日 ${fmtPct(m.ma20_slope_5d, 2)}`} />
        <MetricCell label="MA60" value={fmtNum(m.ma60)} hint={`60 日 ${fmtPct(m.ret60)}`} />
        <MetricCell label="20日年化波动" value={m.vol20_annual === null ? "—" : `${(m.vol20_annual * 100).toFixed(1)}%`} hint={`${m.vol_level} · 1年分位 ${fmtPct(m.vol_percentile_1y, 0)}`} />
        <MetricCell label="量能（5/20日）" value={m.amount_ratio_5_20 === null ? "—" : m.amount_ratio_5_20.toFixed(2)} hint={`${m.volume_level} · 成交额估算`} />
        <MetricCell label="市场宽度" value={breadthPct === null ? "—" : `${breadthPct.toFixed(0)}%`} hint={`站上 MA20 的占比`} />
      </div>

      <div className="mb-4 grid gap-4 lg:grid-cols-[1.15fr_1fr]">
        {/* evidence */}
        <Card className="p-4">
          <SectionHeader title="判定证据" hint="规则 → 观测值 → 结论" icon={<Gauge size={15} />} />
          <div className="mt-2 divide-y divide-line">
            {(market.evidence ?? []).map((row) => (
              <div key={row.rule} className="flex items-baseline justify-between gap-3 py-2 text-sm">
                <span className="min-w-0 flex-1 text-text-secondary">{row.rule}</span>
                <span className="tabular-nums text-text">{row.observed}</span>
                <span className="w-14 shrink-0 text-right font-medium text-text">{row.verdict}</span>
              </div>
            ))}
          </div>
          <p className="mt-3 text-2xs leading-relaxed text-text-muted">
            规则固定写在代码里，同一输入永远得到同一标签；不含大模型主观判断。
          </p>
        </Card>

        {/* sectors */}
        <Card className="p-4">
          <SectionHeader title="行业相对强弱" hint="行业 ETF 代理，非官方行业分类" icon={<Layers size={15} />} />
          <div className="mt-2 space-y-1.5">
            {(m.sectors ?? []).slice(0, 8).map((sector) => {
              const magnitude = Math.min(48, Math.abs(sector.ret20) * 260);
              const positive = sector.ret20 >= 0;
              return (
                <div key={sector.symbol} className="flex items-center gap-2 text-sm">
                  <span className="w-16 shrink-0 truncate text-text-secondary">{sector.name}</span>
                  <div className="relative h-[6px] flex-1 rounded-full bg-surface-2">
                    <span className="absolute left-1/2 top-[-2px] h-[10px] w-px -translate-x-1/2 bg-line" />
                    <div
                      className={cn("absolute top-0 h-full rounded-full", positive ? "bg-up" : "bg-down")}
                      style={{
                        width: `${Math.max(2, magnitude)}%`,
                        left: positive ? "50%" : `${50 - Math.max(2, magnitude)}%`,
                      }}
                    />
                  </div>
                  <span className={cn("w-14 shrink-0 text-right tabular-nums", positive ? "text-up" : "text-down")}>
                    {fmtPct(sector.ret20)}
                  </span>
                </div>
              );
            })}
          </div>
          <p className="mt-3 text-2xs leading-relaxed text-text-muted">
            相对强弱按 20 日涨幅排名；ETF 与其跟踪行业并非完全一致，仅作方向参考。
          </p>
        </Card>
      </div>

      {/* history */}
      <Card className="p-4">
        <SectionHeader
          title="状态变迁"
          hint={market.history_note ?? "仅用指数趋势与波动重建"}
          icon={<Waves size={15} />}
        />
        <div className="mt-3">
          <LineChart
            height={190}
            series={[
              {
                label: "沪深300（归一化）",
                color: "var(--accent)",
                area: true,
                points: history.length
                  ? history.map((h) => ({ date: h.date, value: (h.close / history[0].close) * 100 }))
                  : [],
              },
            ]}
            format={(v) => `${v.toFixed(0)}`}
          />
        </div>
        {history.length ? (
          <div className="mt-2">
            <div className="flex h-2 w-full overflow-hidden rounded-full">
              {history.map((h) => (
                <span
                  key={h.date}
                  title={`${h.date} · ${h.label_text}`}
                  className={cn("h-full flex-1", STATE_STYLE[h.label]?.dot ?? "bg-text-muted")}
                  style={{ opacity: 0.75 }}
                />
              ))}
            </div>
            <div className="mt-1 flex justify-between text-2xs text-text-muted">
              <span>{history[0].date}</span>
              <span>{history[history.length - 1].date}</span>
            </div>
          </div>
        ) : null}
      </Card>

      {/* rules */}
      <details className="mt-4 rounded-card border border-line bg-surface">
        <summary className="cursor-pointer px-4 py-3 text-sm font-medium text-text-secondary">
          判定规则与口径（{market.rules?.length ?? 0} 条）
        </summary>
        <div className="border-t border-line px-4 py-3">
          <ol className="list-decimal space-y-1.5 pl-4 text-sm text-text-secondary">
            {(market.rules ?? []).map((rule) => (
              <li key={rule}>{rule}</li>
            ))}
          </ol>
          <div className="mt-3 grid gap-2 text-2xs text-text-muted sm:grid-cols-2">
            <div className="flex items-start gap-1.5">
              <Percent size={12} className="mt-0.5 shrink-0" />
              波动率分位基于近 250 个交易日，历史不足时自动缩短窗口并标注。
            </div>
            <div className="flex items-start gap-1.5">
              <ArrowUpRight size={12} className="mt-0.5 shrink-0" />
              数据来自公开网页接口，延迟以秒到分钟计，不是交易所实时行情。
            </div>
          </div>
        </div>
      </details>

      {market.universe?.coverage_note ? (
        <p className="mt-3 flex items-start gap-1.5 text-2xs leading-relaxed text-text-muted">
          <AlertTriangle size={12} className="mt-0.5 shrink-0" />
          覆盖范围：{market.universe.coverage_note}
        </p>
      ) : null}
      {!m.sectors?.length ? (
        <p className="mt-2 flex items-center gap-1.5 text-2xs text-text-muted">
          <CircleSlash size={12} /> 行业 ETF 日线未取到，行业相对强弱本次不展示。
        </p>
      ) : null}
    </PageFrame>
  );
}
