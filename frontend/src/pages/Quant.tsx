/**
 * 「量化研究」— reproducible experiments, shown with the bias they carry.
 *
 * The decisive comparison on this page is against the **equal-weight basket of the same
 * universe**, not against 沪深300. A strategy drawn from today's most-traded names can beat
 * the index purely because the pool was selected after the fact; only the equal-weight
 * line removes that illusion.
 */

import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, Beaker, FlaskConical, LineChart as LineIcon, ShieldQuestion, Terminal } from "lucide-react";
import { cn } from "../lib/cn";
import { Card, EmptyState, SectionHeader, StatusBar, Tag, TableShell, Td, Th } from "../components/ui";
import { PageFrame } from "../components/PageFrame";
import { LineChart, drawdownSeries } from "../components/LineChart";
import { fmtNum, fmtPct, useResearchBoard } from "../lib/useResearchBoard";
import type { Experiment } from "../api/research";

function Stat({ label, value, hint, tone }: { label: string; value: string; hint?: string; tone?: "up" | "down" }) {
  return (
    <div className="rounded-card border border-line bg-surface px-3 py-2.5">
      <div className="text-2xs uppercase tracking-[0.06em] text-text-muted">{label}</div>
      <div
        className={cn(
          "mt-0.5 text-lg font-semibold tabular-nums tracking-[-0.01em]",
          tone === "up" ? "text-up" : tone === "down" ? "text-down" : "text-text",
        )}
      >
        {value}
      </div>
      {hint ? <div className="mt-0.5 text-2xs text-text-muted">{hint}</div> : null}
    </div>
  );
}

function SignedPct({ value }: { value: number | null | undefined }) {
  const tone = (value ?? 0) >= 0 ? "text-up" : "text-down";
  return <span className={cn("tabular-nums", tone)}>{fmtPct(value)}</span>;
}

export function Quant() {
  const { board, loading, error } = useResearchBoard();
  const experiments = board?.experiments ?? [];
  const [selectedId, setSelectedId] = useState<string | null>(null);

  useEffect(() => {
    if (!selectedId && experiments.length) setSelectedId(experiments[0].id);
  }, [experiments, selectedId]);

  const selected: Experiment | undefined = useMemo(
    () => experiments.find((e) => e.id === selectedId) ?? experiments[0],
    [experiments, selectedId],
  );

  const curves = useMemo(() => {
    if (!selected?.equity_curve?.length) return null;
    const base = selected.equity_curve[0].equity;
    const normalise = (v: number) => (v / base) * 100;
    const strategy = selected.equity_curve.map((p) => ({ date: p.date, value: normalise(p.equity) }));
    const index = selected.equity_curve
      .filter((p) => p.benchmark !== undefined)
      .map((p) => ({ date: p.date, value: normalise(p.benchmark as number) }));
    const equal = selected.equity_curve
      .filter((p) => p.equal_weight !== undefined)
      .map((p) => ({ date: p.date, value: normalise(p.equal_weight as number) }));
    return { strategy, index, equal, drawdown: drawdownSeries(strategy) };
  }, [selected]);

  if (loading) {
    return (
      <PageFrame eyebrow="研究 / 量化实验" title="量化研究实验室" description="读取本机实验数据…">
        <div className="h-40 animate-pulse rounded-card border border-line bg-surface-2" />
      </PageFrame>
    );
  }

  if (error || !board || board.status !== "READY") {
    return (
      <PageFrame eyebrow="研究 / 量化实验" title="量化研究实验室" description="可复现的策略实验与净值曲线">
        <StatusBar tone="warn" title="研究数据尚未就绪">
          {error ?? board?.message ?? "快照尚未生成"}
          {board?.build?.step ? ` · 当前步骤：${board.build.step}` : ""}
        </StatusBar>
      </PageFrame>
    );
  }

  if (!experiments.length) {
    return (
      <PageFrame eyebrow="研究 / 量化实验" title="量化研究实验室" description="尚无实验">
        <EmptyState icon={<Beaker size={20} />} title="还没有跑过实验" hint="运行 research-build 后会在此列出每个实验的净值、回撤与分状态绩效。" />
      </PageFrame>
    );
  }

  const m = selected?.metrics ?? {};

  return (
    <PageFrame
      eyebrow="研究 / 量化实验"
      title="量化研究实验室"
      description="每个实验都有数据版本、交易成本、净值曲线与失效说明；跑输基准也照原样展示。"
      actions={
        <div className="text-right text-2xs text-text-muted">
          <div>数据集 {board.dataset?.id}</div>
          <div className="tabular-nums">
            {board.dataset?.start} → {board.dataset?.end}
          </div>
          <div>{board.dataset?.symbols} 只 · {fmtNum((board.dataset?.rows ?? 0) / 10000, 1)} 万根日线</div>
        </div>
      }
    >
      <div className="mb-4">
        <StatusBar tone="warn" title="收益口径：先看「相对同池等权」" right="选择偏差未消除">
          {board.bias_note}
        </StatusBar>
      </div>

      {/* comparison table */}
      <Card className="mb-4 overflow-hidden">
        <div className="flex items-center justify-between px-4 pt-3">
          <SectionHeader title="策略对比" hint="同一数据集、同一成本假设、同一时间窗" icon={<FlaskConical size={15} />} />
        </div>
        <div className="mt-2 overflow-x-auto">
          <TableShell className="min-w-[820px]">
            <thead>
              <tr>
                <Th>策略</Th>
                <Th>观察</Th>
                <Th>调仓</Th>
                <Th align="right">总收益</Th>
                <Th align="right">沪深300</Th>
                <Th align="right">同池等权</Th>
                <Th align="right">相对等权</Th>
                <Th align="right">最大回撤</Th>
                <Th align="right">Sharpe</Th>
                <Th align="right">交易</Th>
              </tr>
            </thead>
            <tbody>
              {(board.comparison ?? []).map((row) => {
                const exp = experiments.find((e) => e.id === row.id);
                const equal = exp?.metrics?.equal_weight_total_return ?? null;
                const active = row.id === selected?.id;
                return (
                  <tr
                    key={row.id}
                    onClick={() => setSelectedId(row.id)}
                    className={cn("cursor-pointer transition-colors hover:bg-hover", active && "bg-nav-selected")}
                  >
                    <Td>
                      <span className="font-medium text-text">{row.label}</span>
                    </Td>
                    <Td align="right">{row.lookback} 日</Td>
                    <Td align="right">{row.rebalance} 日</Td>
                    <Td align="right"><SignedPct value={row.total_return} /></Td>
                    <Td align="right" className="text-text-secondary">{fmtPct(row.benchmark_return)}</Td>
                    <Td align="right" className="text-text-secondary">{fmtPct(equal)}</Td>
                    <Td align="right"><SignedPct value={exp?.metrics?.excess_vs_equal_weight ?? null} /></Td>
                    <Td align="right" className="tabular-nums text-text-secondary">{fmtPct(row.max_drawdown)}</Td>
                    <Td align="right" className="tabular-nums text-text-secondary">{row.sharpe?.toFixed(2) ?? "—"}</Td>
                    <Td align="right" className="tabular-nums text-text-muted">{row.trade_count ?? "—"}</Td>
                  </tr>
                );
              })}
            </tbody>
          </TableShell>
        </div>
        <p className="px-4 pb-3 pt-1 text-2xs text-text-muted">点击任意行切换下方详情；“相对等权”为负说明策略跑输同池等权持有。</p>
      </Card>

      {selected ? (
        <>
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <h2 className="text-md font-semibold text-text">{selected.label}</h2>
            <Tag tone="neutral">{selected.params.lookback} 日观察 · {selected.params.rebalance_days} 日调仓 · {selected.params.top_k} 只持仓</Tag>
            <Tag tone={selected.status === "OK" ? "ok" : "warn"}>{selected.status}</Tag>
            <span className="text-2xs text-text-muted">实验 {selected.id}</span>
          </div>
          <p className="mb-3 max-w-[860px] text-sm text-text-secondary">{selected.description}</p>

          <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-8">
            <Stat label="总收益" value={fmtPct(m.total_return)} tone={(m.total_return ?? 0) >= 0 ? "up" : "down"} />
            <Stat label="同池等权" value={fmtPct(m.equal_weight_total_return)} />
            <Stat label="相对等权" value={fmtPct(m.excess_vs_equal_weight)} tone={(m.excess_vs_equal_weight ?? 0) >= 0 ? "up" : "down"} />
            <Stat label="沪深300" value={fmtPct(m.benchmark_total_return)} />
            <Stat label="最大回撤" value={fmtPct(m.max_drawdown)} tone="down" hint={m.max_drawdown_trough ?? undefined} />
            <Stat label="Sharpe" value={m.sharpe?.toFixed(2) ?? "—"} hint={`年化波动 ${fmtPct(m.annual_vol)}`} />
            <Stat label="年化换手" value={m.turnover_annual === null || m.turnover_annual === undefined ? "—" : `${m.turnover_annual.toFixed(1)}x`} hint={`${m.trade_count ?? 0} 笔成交`} />
            <Stat label="费用合计" value={`¥${fmtNum(m.total_fees ?? 0, 0)}`} hint={`胜率 ${fmtPct(m.win_rate)}`} />
          </div>

          <Card className="mb-4 p-4">
            <SectionHeader title="净值曲线（起点 = 100）" hint="含佣金、印花税与滑点" icon={<LineIcon size={15} />} />
            <div className="mt-3">
              <LineChart
                height={250}
                series={[
                  { label: selected.label, color: "var(--accent)", points: curves?.strategy ?? [], area: true },
                  { label: "同池等权", color: "var(--warning)", points: curves?.equal ?? [], dashed: true },
                  { label: "沪深300", color: "var(--text-muted)", points: curves?.index ?? [], dashed: true },
                ]}
                format={(v) => v.toFixed(1)}
              />
            </div>
            <div className="mt-4 border-t border-line pt-3">
              <div className="mb-1 text-2xs uppercase tracking-[0.06em] text-text-muted">回撤（%）</div>
              <LineChart
                height={110}
                showLegend={false}
                series={[{ label: "回撤", color: "var(--warning)", points: curves?.drawdown ?? [], area: true }]}
                format={(v) => `${v.toFixed(1)}%`}
              />
            </div>
          </Card>

          <div className="mb-4 grid gap-4 lg:grid-cols-2">
            <Card className="p-4">
              <SectionHeader title="分市场状态绩效" hint="按当时已知的状态归属，不回溯改写" />
              <div className="mt-2 divide-y divide-line">
                {Object.entries(selected.regime_performance ?? {}).map(([key, value]) => (
                  <div key={key} className="flex items-center justify-between gap-3 py-2 text-sm">
                    <span className="text-text-secondary">{value.label}</span>
                    <span className="tabular-nums text-text-muted">{value.days} 天</span>
                    <span className="w-16 text-right tabular-nums text-text-muted">{fmtPct(value.avg_daily, 2)}/日</span>
                    <span className={cn("w-16 text-right tabular-nums", value.cumulative >= 0 ? "text-up" : "text-down")}>
                      {fmtPct(value.cumulative)}
                    </span>
                  </div>
                ))}
                {!Object.keys(selected.regime_performance ?? {}).length ? (
                  <p className="py-2 text-sm text-text-muted">该实验没有可归属的状态区间。</p>
                ) : null}
              </div>
            </Card>

            <Card className="p-4">
              <SectionHeader title="假设与复现" hint="任何一条不成立，结论就不可信" icon={<ShieldQuestion size={15} />} />
              <ul className="mt-2 space-y-1.5 text-sm text-text-secondary">
                {(selected.assumptions ?? []).map((item) => (
                  <li key={item} className="flex gap-1.5">
                    <span className="mt-[7px] h-1 w-1 shrink-0 rounded-full bg-text-muted" />
                    {item}
                  </li>
                ))}
              </ul>
              <div className="mt-3 flex items-start gap-1.5 rounded-control border border-line bg-surface-2 px-2.5 py-2 text-2xs text-text-muted">
                <Terminal size={12} className="mt-0.5 shrink-0" />
                <code className="break-all font-mono">{selected.reproduce}</code>
              </div>
            </Card>
          </div>

          <details className="rounded-card border border-line bg-surface">
            <summary className="cursor-pointer px-4 py-3 text-sm font-medium text-text-secondary">
              数据集与口径（{board.dataset?.symbols} 只 / {board.dataset?.rows} 行）
            </summary>
            <div className="border-t border-line px-4 py-3 text-sm text-text-secondary">
              <p><span className="text-text-muted">来源：</span>{board.dataset?.source}</p>
              <p className="mt-1"><span className="text-text-muted">说明：</span>{board.dataset?.note}</p>
              <p className="mt-1"><span className="text-text-muted">股票池：</span>{board.dataset?.universe?.rule}</p>
              <p className="mt-2 flex items-start gap-1.5 text-2xs text-text-muted">
                <AlertTriangle size={12} className="mt-0.5 shrink-0" />
                股票池按构建当日成交额选出，退市与长期停牌样本缺失；历史区间受免费接口上限约束。
              </p>
            </div>
          </details>
        </>
      ) : null}
    </PageFrame>
  );
}
