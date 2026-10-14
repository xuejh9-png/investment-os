/**
 * 「持仓」— facts, reconciliation and coverage come before performance.
 * Three asset tiers are kept visually distinct so a screenshot snapshot is never read
 * as a reconciled current account, and a partial book never renders a full-portfolio
 * percentage.
 */

import { ArrowRight, FileUp, Scale } from "lucide-react";
import { useApp } from "../state/app";
import { formatDateTime, formatMoney, formatQuantity, EM_DASH, UNKNOWN } from "../lib/format";
import {
  Card,
  MetricTile,
  SectionHeader,
  StatusBar,
  TableShell,
  Tag,
  Td,
  Th,
  ProvenanceChip,
  LinkButton,
  ReliabilityChip,
} from "../components/ui";
import { PageFrame } from "../components/PageFrame";
import type { Route } from "../router";
import type { Holding } from "../types";

const RESEARCH_STATE_LABEL: Record<Holding["research_state"], string> = {
  undiscovered: "待发现",
  screening: "初步筛选",
  deep_research: "深度研究",
  tracking: "持续跟踪",
  paused: "暂停",
  thesis_broken: "假设失效",
};

export function Holdings({ navigate }: { navigate: (route: Route) => void }) {
  const { data, openDetail } = useApp();
  const account = data.accounts[0];
  const verifiedValue = data.holdings.reduce((sum, h) => sum + (h.market_value ?? 0), 0);
  const hasUnpriced = data.holdings.some((h) => h.market_value === null);
  const isSnapshotOnly = account?.tier === "screenshot_snapshot";

  return (
    <PageFrame
      eyebrow="我的资产"
      title="持仓与资产完整性"
      description="第一优先级是事实、对账与数据覆盖，其次才是收益表现。截图快照、已核实账户资产与完整投资组合是三个不同层次。"
    >
      <div className="mb-4">
        {isSnapshotOnly ? (
          <StatusBar tone="warn" title="无账户连接：仅历史截图" right="演示状态 · 待核验">
            可列示截图下的持仓历史，但组合现金比例、今日回报与风险敞口不计入完整投资组合。
          </StatusBar>
        ) : hasUnpriced ? (
          <StatusBar tone="warn" title="部分标的缺少合格报价" right="演示状态 · 待核验">
            缺失资产按「未知」处理，不用演示行情或旧截图价填充；因此市值与盈亏不可计算。
          </StatusBar>
        ) : (
          <StatusBar tone="ok" title="已核实账户资产（1 个账户，部分资产）" right={`数据截至 ${formatDateTime(data.health.checked_at)}`}>
            覆盖 {data.holdings.length} 只证券；现金与未连接账户仍为未知。
          </StatusBar>
        )}
      </div>

      {/* KPI row — every tile that cannot be computed says why in Chinese */}
      <div className="mb-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <MetricTile
          title="已确认总资产"
          value={isSnapshotOnly || hasUnpriced ? EM_DASH : formatMoney(verifiedValue + (account?.verified_cash ?? 0))}
          reason={
            isSnapshotOnly
              ? "缺少已核实账户余额，核验前不生成汇总数"
              : hasUnpriced
                ? "存在无合格报价的标的，不能汇总"
                : "仅覆盖已核实账户；约 15 万元总投资资产的其余部分未接入"
          }
        />
        <MetricTile
          title="账户覆盖率"
          value={isSnapshotOnly ? EM_DASH : "1 / 1"}
          reason={isSnapshotOnly ? "缺少授权连接" : "已知账户 1 个；是否有其他券商账户未确认"}
        />
        <MetricTile
          title="今日收益"
          value={EM_DASH}
          reason="需要同一交易日的有效行情与完整账户；不计算示意数字"
        />
        <MetricTile
          title="现金与其他资产"
          value={isSnapshotOnly ? EM_DASH : formatMoney(account?.verified_cash ?? null)}
          reason={isSnapshotOnly ? "不能推测账户余额" : "仅含已核实现金；未连接账户与负债仍未知"}
        />
      </div>

      <section className="mb-6">
        <SectionHeader
          title="我的证券"
          hint="历史截图样例 · 数量并非实时；报价只采用合格来源，演示数据已在上游排除"
          right={`${data.holdings.length} 只`}
        />
        <TableShell>
          <thead>
            <tr>
              <Th>名称 / 代码</Th>
              <Th>关联账户</Th>
              <Th align="right">数量</Th>
              <Th align="right">最新有效报价</Th>
              <Th align="right">市值</Th>
              <Th align="right">成本（可信度）</Th>
              <Th align="right">未实现盈亏</Th>
              <Th>数据状态</Th>
              <Th>研究状态</Th>
            </tr>
          </thead>
          <tbody>
            {data.holdings.map((h) => (
              <tr key={h.id} className="transition-colors duration-150 hover:bg-surface-2">
                <Td>
                  <button
                    type="button"
                    onClick={() => openDetail(h.symbol)}
                    className="text-left font-semibold text-text hover:text-accent"
                  >
                    {h.name}
                  </button>
                  <div className="text-2xs text-text-muted">
                    {h.symbol} · {h.market} · {h.asset_type === "etf" ? "ETF" : "股票"}
                  </div>
                </Td>
                <Td>
                  <span className="text-text-secondary">{account?.name ?? UNKNOWN}</span>
                </Td>
                <Td align="right">{formatQuantity(h.quantity)}</Td>
                <Td align="right">
                  {h.mark_price === null ? (
                    <span className="text-warn">不可用</span>
                  ) : (
                    <>
                      <div className="metric">{h.mark_price.toFixed(4)}</div>
                      <div className="text-2xs text-text-muted">{h.mark_price_date ?? EM_DASH}</div>
                    </>
                  )}
                </Td>
                <Td align="right">{formatMoney(h.market_value)}</Td>
                <Td align="right">
                  <div className="metric">{h.average_cost === null ? EM_DASH : h.average_cost.toFixed(4)}</div>
                  <div className="text-2xs text-text-muted">
                    {h.cost_is_derived ? (
                      <Tag tone="warn" title="由截图市值 − 截图浮动盈亏推导，非券商流水">
                        推导值
                      </Tag>
                    ) : (
                      "券商流水"
                    )}
                  </div>
                </Td>
                <Td align="right">
                  {h.unrealized_pnl === null ? (
                    <span className="text-warn">不可计算</span>
                  ) : (
                    <span className={h.unrealized_pnl >= 0 ? "text-up" : "text-down"}>
                      {formatMoney(h.unrealized_pnl)}
                    </span>
                  )}
                </Td>
                <Td>
                  <div className="flex flex-col gap-1">
                    <ReliabilityChip
                      value={h.mark_price === null ? "unavailable" : h.stale ? "stale" : "unverified"}
                    />
                    {h.needs_reconciliation ? (
                      <span className="text-2xs text-warn">ETF 份额变化待核账，不输出精确收益结论</span>
                    ) : null}
                  </div>
                </Td>
                <Td>
                  <Tag tone={h.research_state === "deep_research" ? "accent" : "neutral"}>
                    {RESEARCH_STATE_LABEL[h.research_state]}
                  </Tag>
                </Td>
              </tr>
            ))}
          </tbody>
        </TableShell>
        <p className="mt-2 text-2xs leading-[16px] text-text-muted">
          行情刷新后的差异按标的数统计（例如「已更新 2，未变化 6，失败 0」），不使用数据库写入次数。股票涨跌在 A 股语境按红涨绿跌，但风险严重度与涨跌方向无关。
        </p>
      </section>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card className="p-3.5">
          <div className="mb-2 flex items-center gap-2">
            <FileUp size={15} className="text-text-muted" />
            <h2 className="text-base font-semibold text-text">账户导入与对账历史</h2>
          </div>
          <ul className="space-y-2 text-base">
            <li className="flex items-start justify-between gap-3">
              <span className="min-w-0">
                <span className="block text-text">券商导出文件（CSV/XLSX）</span>
                <span className="block text-2xs text-text-muted">支持路径：拖拽导入 + 指定目录变化检测；不读取其他文件</span>
              </span>
              <Tag tone="warn">未配置</Tag>
            </li>
            <li className="flex items-start justify-between gap-3">
              <span className="min-w-0">
                <span className="block text-text">券商只读授权接口</span>
                <span className="block text-2xs text-text-muted">需确认券商与授权范围；未授权前不宣称自动同步</span>
              </span>
              <Tag tone="neutral">待确认</Tag>
            </li>
            <li className="flex items-start justify-between gap-3">
              <span className="min-w-0">
                <span className="block text-text">历史截图快照</span>
                <span className="block text-2xs text-text-muted">2026-10-09 · 人工核实前不计入「当前账户资产」</span>
              </span>
              <Tag tone="neutral">快照</Tag>
            </li>
          </ul>
          <p className="mt-2.5 border-t border-line pt-2.5 text-2xs leading-[16px] text-text-muted">
            重复导入同一文件时，第二次新增笔数应为 0，并提示「已识别为重复导入」。同一流水按「外部交易 ID + 账户 + 日期 + 证券 + 行为 + 数量」幂等。
          </p>
        </Card>

        <Card className="p-3.5">
          <div className="mb-2 flex items-center gap-2">
            <Scale size={15} className="text-text-muted" />
            <h2 className="text-base font-semibold text-text">对账条件与口径</h2>
          </div>
          <div className="rounded-control border border-line bg-surface-2 p-2.5 font-mono text-2xs leading-[18px] text-text-secondary">
            已知证券市值 + 已确认账户现金 + 已确认其他资产 − 已确认负债
            <br />
            = 已核实的对应账户资产总额（允许已知估值时点差）
          </div>
          <ul className="mt-2.5 space-y-1.5 text-base text-text-secondary">
            <li>
              <span className="text-text-muted">部分资产占比</span> 与{" "}
              <span className="text-text-muted">全部资产占比</span> 不能互换，页面会标出用的是哪个分母。
            </li>
            <li>未接入全部账户时，不展示「现金比例 0.9%」这类未经证明的数字。</li>
            <li>账户证券 + 现金与券商总额不符时，提示差额、交易日期、数据来源与可疑明细。</li>
          </ul>
          <div className="mt-2.5 border-t border-line pt-2.5">
            <ProvenanceChip
              provenance={{
                kind: "user_snapshot_screenshot",
                label: "成本与数量来自用户提供的历史截图（2026-10-09）",
                source_ref: null,
                as_of: "2026-10-09T00:00:00+08:00",
                checked_at: null,
                is_demo: true,
              }}
            />
          </div>
        </Card>
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-4 rounded-card border border-line bg-surface-2 px-3.5 py-3">
        <span className="text-base text-text-secondary">
          要看单只标的的报价来源、成本可信度与研究入口，点击表格里的名称打开详情抽屉。
        </span>
        <LinkButton onClick={() => openDetail(data.holdings[0]?.symbol ?? null)}>
          打开 {data.holdings[0]?.name} 详情抽屉 <ArrowRight size={13} />
        </LinkButton>
        <LinkButton onClick={() => navigate({ name: "research" })} className="text-text-muted">
          进入研究页
        </LinkButton>
      </div>
    </PageFrame>
  );
}
