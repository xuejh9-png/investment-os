/**
 * 「机会」— candidate screening, not a recommendation engine.
 *
 * Every candidate explains why it is in the pool, why it is held back, what evidence is
 * missing, how far it is from the user's own condition, and which risks are unresolved.
 * A low PB alone never triggers a "cheap, buy" reading (PRD §4.4).
 */

import { useState } from "react";
import { AlertTriangle, Filter, Info } from "lucide-react";
import { cn } from "../lib/cn";
import { useApp } from "../state/app";
import { Card, SectionHeader, StatusBar, TableShell, Tag, Td, Th, LinkButton } from "../components/ui";
import { PageFrame } from "../components/PageFrame";
import type { Route } from "../router";
import type { OpportunityCandidate } from "../types";

const SECTOR_LABEL: Record<OpportunityCandidate["sector_group"], string> = {
  non_financial: "非金融企业",
  bank: "银行（金融分型）",
  broker: "券商（金融分型）",
  insurer: "保险（金融分型）",
  etf: "ETF",
};

const COVERAGE_TAG: Record<OpportunityCandidate["data_coverage"], { tone: "warn" | "neutral" | "ok"; label: string }> = {
  missing: { tone: "warn", label: "缺数据" },
  partial: { tone: "neutral", label: "部分覆盖" },
  sufficient: { tone: "ok", label: "证据达标" },
};

const STAGE_LABEL: Record<OpportunityCandidate["stage"], string> = {
  screened: "初筛",
  deep_research: "深研",
  tracking: "跟踪",
};

const FILTERS = ["非金融企业", "低 PB 候选", "现金流质量", "风险排除", "报告期"] as const;

export function Opportunities({ navigate }: { navigate: (route: Route) => void }) {
  const { data } = useApp();
  const [active, setActive] = useState<string[]>([]);

  const toggle = (name: string) =>
    setActive((prev) => (prev.includes(name) ? prev.filter((p) => p !== name) : [...prev, name]));

  const cohort = data.opportunities.filter((c) => c.sector_group !== "bank" && c.sector_group !== "broker" && c.sector_group !== "insurer");
  const financial = data.opportunities.filter((c) => ["bank", "broker", "insurer"].includes(c.sector_group));

  return (
    <PageFrame
      eyebrow="估值与资产质量筛选"
      title="机会雷达"
      description="先筛选候选资产，再分析资产折价与价值陷阱；不是自动推荐买卖。低 PB、低 PE、亏损幅度变小都不能独立触发「低估买入」。"
    >
      <div className="mb-4">
        <StatusBar tone="warn" title="全市场财报覆盖未验证，以下候选仅用于展示界面" right="缺失不等于安全">
          未达到证据质量标准的候选停留在「初筛候选 / 未确认」，不会被打上「值得买」。
        </StatusBar>
      </div>

      {/* filters */}
      <div className="mb-4 flex flex-wrap items-center gap-1.5">
        <span className="mr-1 inline-flex items-center gap-1 text-sm text-text-muted">
          <Filter size={13} /> 筛选
        </span>
        {FILTERS.map((f) => (
          <button
            key={f}
            type="button"
            onClick={() => toggle(f)}
            aria-pressed={active.includes(f)}
            className={cn(
              "rounded-control border border-line px-2 py-1 text-sm transition-colors duration-150",
              active.includes(f) ? "bg-nav-selected font-semibold text-text" : "text-text-muted hover:bg-hover",
            )}
          >
            {f} ▾
          </button>
        ))}
        <span className="ml-1 text-2xs text-text-muted">筛选条件均为可点击查看参数与来源的占位，尚未接入真实财报。</span>
      </div>

      <section className="mb-6">
        <SectionHeader
          title="等待核验的候选（非金融企业）"
          hint="研究优先级 ≠ 投资推荐"
          right={`${cohort.length} 个候选`}
        />
        <TableShell className="min-w-0">
          <thead>
            <tr>
              <Th>公司</Th>
              <Th>研究方向</Th>
              <Th>初筛信息</Th>
              <Th>主要需要排除的风险</Th>
              <Th>资料覆盖</Th>
              <Th>进度</Th>
              <Th align="right">研究入口</Th>
            </tr>
          </thead>
          <tbody>
            {cohort.map((c) => (
              <tr key={c.symbol} className="align-top transition-colors duration-150 hover:bg-surface-2">
                <Td>
                  <div className="font-semibold text-text">{c.name}</div>
                  <div className="text-2xs text-text-muted">{c.symbol}</div>
                </Td>
                <Td className="text-text-secondary">{c.direction}</Td>
                <Td>
                  <ul className="space-y-0.5">
                    {c.screen_metrics.map((m) => (
                      <li key={m.label} className="text-2xs text-text-secondary">
                        <span className="text-text-muted">{m.label}：</span>
                        {m.value}
                      </li>
                    ))}
                  </ul>
                </Td>
                <Td>
                  <ul className="space-y-1">
                    {c.risk_flags.map((r) => (
                      <li key={r} className="flex items-start gap-1.5 text-2xs text-text-secondary">
                        <AlertTriangle size={11} className="mt-[3px] shrink-0 text-warn" />
                        <span>{r}</span>
                      </li>
                    ))}
                  </ul>
                </Td>
                <Td>
                  <Tag tone={COVERAGE_TAG[c.data_coverage].tone}>{COVERAGE_TAG[c.data_coverage].label}</Tag>
                  <div className="mt-1 text-2xs text-text-muted">{c.distance_to_condition}</div>
                </Td>
                <Td>{STAGE_LABEL[c.stage]}</Td>
                <Td align="right">
                  <LinkButton onClick={() => navigate({ name: "research", symbol: c.symbol })}>研究 →</LinkButton>
                </Td>
              </tr>
            ))}
          </tbody>
        </TableShell>
      </section>

      <section className="mb-6">
        <SectionHeader
          title="金融企业（默认排除在烟蒂策略之外）"
          hint="银行、券商、保险不能沿用非金融企业的资产折价模型"
        />
        <div className="grid gap-3 md:grid-cols-2">
          {financial.map((c) => (
            <Card key={c.symbol} className="p-3.5">
              <div className="mb-1.5 flex flex-wrap items-center gap-2">
                <span className="text-base font-semibold text-text">{c.name}</span>
                <span className="text-2xs text-text-muted">{c.symbol}</span>
                <Tag tone="accent">{SECTOR_LABEL[c.sector_group]}</Tag>
              </div>
              <ul className="space-y-1 text-sm text-text-secondary">
                {c.screen_metrics.map((m) => (
                  <li key={m.label}>
                    <span className="text-text-muted">{m.label}：</span>
                    {m.value}
                  </li>
                ))}
              </ul>
              <p className="mt-2 rounded-control border border-line bg-surface-2 p-2 text-2xs leading-[16px] text-text-secondary">
                {c.exclusion_or_hold_reason}
              </p>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {c.missing_evidence.map((m) => (
                  <Tag key={m} tone="warn">
                    缺 {m}
                  </Tag>
                ))}
              </div>
            </Card>
          ))}
        </div>
      </section>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card className="p-3.5">
          <div className="mb-2 flex items-center gap-2">
            <Info size={14} className="text-text-muted" />
            <h2 className="text-base font-semibold text-text">筛选不能解决的问题</h2>
          </div>
          <p className="text-base leading-[20px] text-text-secondary">
            低 PB 不代表可变现；现金余额也不等于可全部分配。资产受限、关联交易、治理、减值、审计意见，都必须进入反证环节。没有完整现金流或资产质量数据时，标签只能是「初筛候选 / 未确认」。
          </p>
        </Card>
        <Card className="p-3.5">
          <h2 className="mb-2 text-base font-semibold text-text">用户自选条件触发的通知规则</h2>
          <p className="text-base leading-[20px] text-text-secondary">
            「价格或估值越界」与「基本面证据变化」分开通知，只提示有新增价值的信息。单纯的估值越界不会写成「低估买入」。
          </p>
        </Card>
      </div>
    </PageFrame>
  );
}
