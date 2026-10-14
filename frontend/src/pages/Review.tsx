/**
 * 「复盘」— the decision journal.
 *
 * Shows which judgement was supported by facts and which was overturned, and why —
 * not just whether the price went up. Without a trustworthy NAV history no return curve
 * or drawdown is drawn (PRD §4.5, 05 §6).
 */

import { useState } from "react";
import { History, LineChart, Scale } from "lucide-react";
import { cn } from "../lib/cn";
import { useApp } from "../state/app";
import { api } from "../api/client";
import { formatDateTime, EM_DASH } from "../lib/format";
import { Card, EmptyState, SectionHeader, StatusBar, Tag, LinkButton } from "../components/ui";
import { PageFrame } from "../components/PageFrame";
import type { Route } from "../router";
import type { DecisionRecord } from "../types";

const DECISION_LABEL: Record<DecisionRecord["decision_type"], string> = {
  buy: "买入",
  sell: "卖出",
  no_buy: "不买",
  watch: "继续观察",
  thesis_change: "调整假设",
};

export function Review({ navigate }: { navigate: (route: Route) => void }) {
  const { data } = useApp();
  const [selectedId, setSelectedId] = useState<string>(data.decisions[0]?.id ?? "");
  const selected = data.decisions.find((d) => d.id === selectedId) ?? data.decisions[0];

  const isDemoMode = api.mode === "design_fixture";


  return (
    <PageFrame
      eyebrow="投资日志"
      title="判断与复盘"
      description="记录决策前的证据、预期、失效条件，再用新事实评价判断，而不是只看盈亏。没有可信历史净值时不生成收益曲线。"
    >
      <div className="mb-4">
        <StatusBar tone="warn" title="缺少可信历史净值：不生成完整收益曲线或最大回撤数字" right="仍允许定性复盘">
          {isDemoMode
            ? "进出金不明确时不得显示虚假的年化收益。所有「结果」只作为设计演示记录，不是真实投资结果。"
            : "进出金不明确时不显示虚假的年化收益。每条「结果」都保留当时的证据与失效条件，不做盈利归因。"}
        </StatusBar>
      </div>

      {/* review-due list */}
      <section className="mb-6">
        <SectionHeader title="等待复查的投资假设" hint="到期或因事件触发的研究条目" right={`${data.review_due.length} 条`} />
        {data.review_due.length === 0 ? (
          <EmptyState icon={<History size={20} />} title="当前没有到期的复核项" hint="这不代表投资结果为零；仅表示没有到期条目。" />
        ) : (
          <Card className="divide-y divide-line">
            {data.review_due.map((r) => (
              <div key={r.symbol} className="flex flex-wrap items-center gap-3 px-3.5 py-2.5">
                <span className="min-w-0 flex-1">
                  <span className="block text-base font-medium text-text">{r.name}</span>
                  <span className="block text-2xs text-text-muted">{r.reason}</span>
                </span>
                <Tag tone="warn">检查日期 {r.due_at}</Tag>
                <LinkButton onClick={() => navigate({ name: "research", symbol: r.symbol })}>去复核 →</LinkButton>
              </div>
            ))}
          </Card>
        )}
      </section>

      {/* decision journal */}
      <div className="grid gap-4 lg:grid-cols-[300px_minmax(0,1fr)]">
        <Card className="p-0">
          <div className="border-b border-line px-3.5 py-2.5">
            <h2 className="text-base font-semibold text-text">决策记录</h2>
            <p className="text-2xs text-text-muted">
              {data.decisions.length} 条{isDemoMode ? " · 设计演示" : ""}
            </p>
          </div>
          <ul className="divide-y divide-line">
            {data.decisions.map((d) => (
              <li key={d.id}>
                <button
                  type="button"
                  onClick={() => setSelectedId(d.id)}
                  className={cn(
                    "w-full px-3.5 py-2.5 text-left transition-colors duration-150",
                    d.id === selected?.id ? "bg-nav-selected" : "hover:bg-surface-2",
                  )}
                >
                  <div className="flex items-center gap-2">
                    <span className="text-base font-medium text-text">{d.symbol}</span>
                    <Tag tone="neutral">{DECISION_LABEL[d.decision_type]}</Tag>
                  </div>
                  <div className="mt-0.5 truncate text-2xs text-text-muted">
                    信息截止 {d.info_as_of} · {formatDateTime(d.decision_at)}
                  </div>
                  <div className="mt-0.5 line-clamp-2 text-sm text-text-secondary">{d.original_view}</div>
                </button>
              </li>
            ))}
          </ul>
        </Card>

        {selected ? (
          <div className="min-w-0 space-y-4">
            <Card className="p-3.5">
              <div className="mb-2 flex flex-wrap items-center gap-2">
                <span className="text-lg font-semibold text-text">{selected.symbol}</span>
                <Tag tone="accent">{DECISION_LABEL[selected.decision_type]}</Tag>
                <span className="text-2xs text-text-muted">
                  决策于 {formatDateTime(selected.decision_at)} · 当时信息截止 {selected.info_as_of}
                </span>
              </div>

              <div className="space-y-3 text-base">
                <Field label="原始观点">{selected.original_view}</Field>
                <Field label="关键假设">
                  <ul className="list-disc space-y-0.5 pl-4">
                    {selected.key_assumptions.map((a) => (
                      <li key={a}>{a}</li>
                    ))}
                  </ul>
                </Field>
                <Field label="最强反证">
                  <span className="flex items-start gap-1.5">
                    <Scale size={13} className="mt-[5px] shrink-0 text-warn" />
                    {selected.strongest_counterargument}
                  </span>
                </Field>
                <Field label="估值情景">{selected.valuation_scenario}</Field>
                <Field label="预期验证点">
                  <ul className="list-disc space-y-0.5 pl-4">
                    {selected.expected_verification_points.map((p) => (
                      <li key={p}>{p}</li>
                    ))}
                  </ul>
                </Field>
                <Field label="证据链接">
                  {selected.evidence_links.length === 0 ? (
                    <span className="text-text-muted">暂无原始证据链接，因此不作为已核实结论</span>
                  ) : (
                    selected.evidence_links.map((l) => (
                      <a key={l} href={l} className="block text-accent hover:opacity-75">
                        {l}
                      </a>
                    ))
                  )}
                </Field>
              </div>
            </Card>

            <Card className="p-3.5">
              <div className="mb-2 flex items-center gap-2">
                <LineChart size={14} className="text-text-muted" />
                <h2 className="text-base font-semibold text-text">后续验证结果</h2>
              </div>
              {selected.outcome ? (
                <>
                  <p className="text-base leading-[20px] text-text-secondary">{selected.outcome}</p>
                  <p className="mt-1 text-2xs text-text-muted">记录于 {formatDateTime(selected.outcome_recorded_at)}</p>
                </>
              ) : (
                <p className="text-base text-text-muted">
                  尚未记录结果。复盘围绕当时证据与风险判断质量评价，而不是把「不买后上涨」直接归类为投资失败。
                </p>
              )}
            </Card>

            <Card className="p-3.5">
              <h2 className="mb-2 text-base font-semibold text-text">版本历史（谁改了哪段、何时、为什么）</h2>
              <ol className="space-y-2.5">
                {selected.versions.map((v, i) => (
                  <li key={`${v.at}-${i}`} className="border-l-2 border-line pl-2.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-text">{v.by}</span>
                      <span className="text-2xs text-text-muted">{formatDateTime(v.at)}</span>
                      {v.by.includes("AI") ? <Tag tone="warn">未采纳 / 草稿</Tag> : null}
                    </div>
                    <p className="mt-0.5 text-base text-text-secondary">{v.what}</p>
                    <p className="text-2xs text-text-muted">理由：{v.why}</p>
                  </li>
                ))}
              </ol>
              <p className="mt-2.5 border-t border-line pt-2.5 text-2xs leading-[16px] text-text-muted">
                AI 研判经人工修改时，保留谁修改了哪段、何时修改、理由是什么，不覆盖原始版本。
              </p>
            </Card>
          </div>
        ) : null}
      </div>

      <p className="mt-4 text-2xs text-text-muted">
        决策记录的最小字段：标的 · 决策时间 · 类型 · 当时信息截止日 · 原始观点 · 关键假设 · 最强反证 · 估值情景 · 预期验证点 · 证据链接 · 后续验证结果 · 版本历史。{EM_DASH} 未提供即留空，不推测。
      </p>
    </PageFrame>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <div className="mb-0.5 text-2xs font-semibold uppercase tracking-[0.06em] text-text-muted">{label}</div>
      <div className="text-base text-text-secondary">{children}</div>
    </div>
  );
}
