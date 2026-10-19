/**
 * 「机会雷达」— real cross-sectional candidates, not a recommendation engine.
 *
 * Every row is produced by the factor model in `investment_os/research/scanner.py` from
 * the same dataset the experiments use. The page states the coverage (which pool, which
 * date, how many were excluded) because a top-8 list without its denominator is
 * indistinguishable from a whole-market claim.
 */

import { Fragment, useState } from "react";
import { AlertTriangle, ChevronDown, Radar, Search, ShieldAlert, Target } from "lucide-react";
import { cn } from "../lib/cn";
import { Card, EmptyState, SectionHeader, StatusBar, TableShell, Tag, Td, Th } from "../components/ui";
import { PageFrame } from "../components/PageFrame";
import { fmtAmount, fmtPct, useResearchBoard } from "../lib/useResearchBoard";
import type { Route } from "../router";
import type { Candidate } from "../api/research";

function ScoreBar({ score }: { score: number }) {
  return (
    <div className="flex items-center justify-end gap-1.5">
      <div className="h-[5px] w-12 overflow-hidden rounded-full bg-surface-2">
        <div className="h-full rounded-full bg-accent" style={{ width: `${Math.min(100, score * 100)}%` }} />
      </div>
      <span className="w-9 text-right tabular-nums text-text">{score.toFixed(2)}</span>
    </div>
  );
}

function CandidateDetail({ row, navigate }: { row: Candidate; navigate: (route: Route) => void }) {
  return (
    <div className="grid gap-3 border-t border-line bg-surface-2 px-4 py-3 lg:grid-cols-[1fr_1fr_auto]">
      <div>
        <div className="text-2xs uppercase tracking-[0.06em] text-text-muted">为什么入选</div>
        <p className="mt-1 text-sm text-text-secondary">{row.thesis}</p>
        <div className="mt-2 flex flex-wrap gap-1.5">
          {row.factors.map((f) => (
            <span key={f.key} className="rounded border border-line bg-surface px-1.5 py-0.5 text-2xs text-text-secondary">
              {f.label}{" "}
              {f.value === null
                ? "—"
                : f.direction === "low_better"
                  ? `${(f.value * 100).toFixed(1)}%`
                  : f.value.toFixed(f.key === "amount_ratio" ? 2 : 3)}
              {f.percentile !== undefined ? ` · 分位 ${(f.percentile * 100).toFixed(0)}%` : ""}
            </span>
          ))}
        </div>
      </div>
      <div>
        <div className="text-2xs uppercase tracking-[0.06em] text-text-muted">风险与失效</div>
        <p className="mt-1 text-sm text-text-secondary">{row.risk}</p>
        <p className="mt-1.5 flex items-start gap-1 text-sm text-text-secondary">
          <ShieldAlert size={13} className="mt-[3px] shrink-0 text-warn" />
          失效条件：{row.invalidation}
        </p>
        <p className="mt-1.5 text-2xs text-text-muted">{row.catalyst_note}</p>
      </div>
      <div className="flex flex-col items-start gap-2 lg:items-end">
        <button
          type="button"
          onClick={() => navigate({ name: "research", symbol: row.symbol })}
          className="inline-flex items-center gap-1 rounded-control border border-line bg-surface px-2.5 py-1.5 text-sm text-text transition-colors hover:border-accent-soft hover:text-accent"
        >
          <Search size={13} /> 打开研究卡
        </button>
        <span className="text-2xs text-text-muted">数据日 {row.data_as_of}</span>
      </div>
    </div>
  );
}

export function Opportunities({ navigate }: { navigate: (route: Route) => void }) {
  const { board, loading, error } = useResearchBoard();
  const [open, setOpen] = useState<string | null>(null);
  const candidates = board?.candidates;
  const rows = candidates?.candidates ?? [];

  if (loading) {
    return (
      <PageFrame eyebrow="研究 / 机会雷达" title="机会雷达" description="读取本机候选…">
        <div className="h-40 animate-pulse rounded-card border border-line bg-surface-2" />
      </PageFrame>
    );
  }

  if (error || !board || board.status !== "READY" || !candidates?.available) {
    return (
      <PageFrame
        eyebrow="研究 / 机会雷达"
        title="机会雷达"
        description="由真实因子与数据质量门产出候选；不是买入建议。"
      >
        <StatusBar tone="warn" title="本轮没有可用的候选数据">
          {error ?? candidates?.reason ?? board?.message ?? "研究快照尚未生成"}
        </StatusBar>
        <Card className="mt-4 p-4 text-sm text-text-secondary">
          <div className="mb-2 font-medium text-text">恢复步骤</div>
          <ol className="list-decimal space-y-1 pl-4">
            <li>确认桌面版正在运行（研究数据只在本机生成）。</li>
            <li>等待页面顶部提示的构建完成；首次生成通常 30–60 秒。</li>
            <li>
              仍为空时，在终端运行 <code className="font-mono text-xs">python -m investment_os.cli research-build</code>{" "}
              查看失败原因。
            </li>
          </ol>
        </Card>
      </PageFrame>
    );
  }

  return (
    <PageFrame
      eyebrow="研究 / 机会雷达"
      title="机会雷达"
      description="按因子打分排序的研究候选；每条都带数据日期、触发理由、风险与失效条件。"
      actions={
        <div className="text-right text-2xs text-text-muted">
          <div>数据日</div>
          <div className="tabular-nums text-sm text-text">{candidates.as_of}</div>
          <div className="mt-1">{candidates.coverage?.eligible} 只通过质量门</div>
        </div>
      }
    >
      <div className="mb-4">
        <StatusBar tone="warn" title="候选不是买入建议" right={`${rows.length} 个候选`}>
          {candidates.risk_note} 覆盖范围：{candidates.coverage?.coverage_note}
        </StatusBar>
      </div>

      {rows.length === 0 ? (
        <EmptyState
          icon={<Radar size={20} />}
          title="今天没有通过质量门的候选"
          hint={`股票池 ${candidates.coverage?.universe_size ?? 0} 只，其中 ${candidates.coverage?.excluded ?? 0} 只在因子计算阶段被排除。宁可空着，也不拿演示数据填充。`}
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="px-4 pt-3">
            <SectionHeader title="候选名单" hint={candidates.coverage?.method} icon={<Target size={15} />} />
          </div>
          <div className="mt-2 overflow-x-auto">
            <TableShell className="min-w-[940px]">
              <thead>
                <tr>
                  <Th>#</Th>
                  <Th>标的</Th>
                  <Th align="right">评分</Th>
                  <Th align="right">最新价</Th>
                  <Th align="right">20日动量</Th>
                  <Th align="right">20日波动</Th>
                  <Th align="right">距 MA20</Th>
                  <Th align="right">5日均额</Th>
                  <Th>可交易性</Th>
                  <Th>{null}</Th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <Fragment key={row.symbol}>
                    <tr
                      onClick={() => setOpen(open === row.symbol ? null : row.symbol)}
                      className={cn(
                        "cursor-pointer transition-colors hover:bg-hover",
                        open === row.symbol && "bg-nav-selected",
                      )}
                    >
                      <Td className="text-text-muted">{row.rank}</Td>
                      <Td>
                        <div className="font-medium text-text">{row.name}</div>
                        <div className="font-mono text-2xs text-text-muted">{row.symbol}</div>
                      </Td>
                      <Td align="right">
                        <ScoreBar score={row.score} />
                      </Td>
                      <Td align="right" className="tabular-nums">
                        {row.price.toFixed(2)}
                      </Td>
                      <Td align="right">
                        <span className={row.mom20 >= 0 ? "text-up" : "text-down"}>{fmtPct(row.mom20)}</span>
                      </Td>
                      <Td align="right" className="tabular-nums text-text-secondary">
                        {fmtPct(row.vol20)}
                      </Td>
                      <Td align="right" className="tabular-nums text-text-secondary">
                        {fmtPct(row.ma20_gap)}
                      </Td>
                      <Td align="right" className="tabular-nums text-text-secondary">
                        {fmtAmount(row.amount_5d)}
                      </Td>
                      <Td>
                        <Tag tone={row.suspended ? "warn" : "neutral"}>{row.tradable.status}</Tag>
                      </Td>
                      <Td align="right">
                        <ChevronDown
                          size={14}
                          className={cn("text-text-muted transition-transform", open === row.symbol && "rotate-180")}
                        />
                      </Td>
                    </tr>
                    {open === row.symbol ? (
                      <tr>
                        <td colSpan={10} className="p-0">
                          <CandidateDetail row={row} navigate={navigate} />
                        </td>
                      </tr>
                    ) : null}
                  </Fragment>
                ))}
              </tbody>
            </TableShell>
          </div>
        </Card>
      )}

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card className="p-4">
          <SectionHeader title="打分方法" hint="固定权重，可复算" />
          <p className="mt-1 text-sm text-text-secondary">{candidates.coverage?.method}</p>
          <p className="mt-2 text-2xs leading-relaxed text-text-muted">
            冷启动或数据不足时，候选表会空着并给出缺项说明，不用演示数据填充。候选进入研究卡后仍需人工补基本面与事件证据。
          </p>
        </Card>
        <Card className="p-4">
          <SectionHeader
            title="因子计算阶段排除"
            hint={`${candidates.coverage?.excluded ?? 0} 只；数据集已先通过质量门`}
            icon={<AlertTriangle size={15} />}
          />
          <div className="mt-2 space-y-1">
            {(candidates.coverage?.excluded_sample ?? []).slice(0, 6).map((item) => (
              <div key={item.symbol} className="flex items-baseline justify-between gap-2 text-sm">
                <span className="font-mono text-2xs text-text-muted">{item.symbol}</span>
                <span className="min-w-0 flex-1 truncate text-right text-text-secondary">{item.reason}</span>
              </div>
            ))}
            {!candidates.coverage?.excluded ? <p className="text-sm text-text-muted">本次没有标的不合格。</p> : null}
          </div>
        </Card>
      </div>
    </PageFrame>
  );
}
